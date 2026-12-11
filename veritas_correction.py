#!/usr/bin/env python3
"""
VERITAS v9 — Correction Loop: BLOCK nao e o fim, e uma ordem de trabalho.

Pedido (Wanderson): quando o gate mostra que a LLM esta errada, o sistema tem
de faze-la entender o erro, BUSCAR a resposta correta numa fonte real, e
trazer a resposta correta verificada. Abstencao so depois de a busca falhar.

Fluxo obrigatorio (host em codigo, fora da LLM):

  pergunta -> rascunho LLM -> gate
    PASS  -> entrega
    BLOCK -> feedback estruturado (claim, razao, evidencia em falta,
             query de busca) -> fetcher confiavel busca fonte real
             -> fonte registada com hash+proveniencia (nunca resumo da LLM)
             -> LLM reescreve SO com a fonte citada -> gate outra vez
             -> repete ate max_rounds
    busca sem fonte confiavel / rounds esgotados -> abstencao honesta
             (nunca o rascunho bloqueado)

Segundo voto semantico: interface plugavel SemanticVerifier
(ENTAILED/CONTRADICTED/NOT_ENOUGH_INFO). Em producao ligar outra LLM/modelo
diferente, temperatura 0, isolado. Mock deterministico incluido p/ testes.
"""
import hashlib, json, re, subprocess, time, urllib.request, urllib.parse
from html.parser import HTMLParser
from dataclasses import dataclass, field, asdict
from typing import Callable, Optional, Protocol
from urllib.parse import urlparse

from veritas_gate import VeritasGate, ABSTENTION_PT, norm, content_words

TRUSTED_ORIGINS = {"fetcher", "file", "api", "transcript", "host"}
REJECTED_ORIGINS = {"llm", "llm_summary", "model", "generated", "draft", "unknown", ""}

# ---------------------------------------------------------------- fontes
@dataclass
class FetchedSource:
    text: str
    url: str = ""
    title: str = ""
    origin: str = "fetcher"          # quem produziu o texto (nunca a LLM)
    fetched_at: float = field(default_factory=time.time)
    sha256: str = ""
    def __post_init__(self):
        if not self.sha256:
            self.sha256 = hashlib.sha256((self.url + "\n" + self.text).encode()).hexdigest()
    def verify_hash(self):
        return self.sha256 == hashlib.sha256((self.url + "\n" + self.text).encode()).hexdigest()

class SourceRejected(Exception):
    pass

class Fetcher(Protocol):
    """Interface do buscador confiavel. Implementacoes: HttpFetcher (allowlist
    de dominios), DictFetcher (testes/demo), ou o search/fetch do host."""
    def fetch(self, query: str) -> list: ...   # -> list[FetchedSource]

class DictFetcher:
    """Fetcher deterministico para testes/demo: query-substring -> fontes."""
    def __init__(self, mapping): self.mapping = mapping; self.calls = []
    def fetch(self, query):
        self.calls.append(query)
        out = []
        for key, sources in self.mapping.items():
            if key.lower() in query.lower():
                out.extend(sources)
        return out

class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts=[]; self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in ("script","style","nav","header","footer","aside"): self.skip+=1
    def handle_endtag(self,tag):
        if tag in ("script","style","nav","header","footer","aside") and self.skip: self.skip-=1
    def handle_data(self,data):
        if not self.skip and data.strip(): self.parts.append(data.strip())
def extract_full_text(raw_html):
    """Texto integral da pagina (nao resumo): paragrafos reais do fetch."""
    ex=_TextExtractor()
    try: ex.feed(raw_html)
    except Exception: pass
    text=re.sub(r"\s+"," "," ".join(ex.parts)).strip()
    return text

class HttpFetcher:
    """Busca HTTP real com allowlist de dominios. Sem allowlist = recusa tudo
    (fail-closed): o host tem de declarar em quem confia."""
    def __init__(self, allowed_domains, timeout=15, max_bytes=2_000_000):
        self.allowed = {d.lower().lstrip(".") for d in allowed_domains}
        self.timeout = timeout; self.max_bytes = max_bytes
    def _domain_ok(self, url):
        host = (urlparse(url).hostname or "").lower()
        return any(host == d or host.endswith("." + d) for d in self.allowed)
    def fetch_url(self, url):
        if not self._domain_ok(url):
            raise SourceRejected(f"dominio fora da allowlist: {url}")
        req = urllib.request.Request(url, headers={"User-Agent": "VeritasFetcher/9"})
        if "/search?" in url or "google.com/search" in url or "duckduckgo.com/?" in url:
            raise SourceRejected("URL de busca nao e fonte: buscar a pagina real")
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            raw = r.read(self.max_bytes).decode("utf-8", "ignore")
            final_url = r.geturl()
        text = extract_full_text(raw)
        if len(text) < 200:
            raise SourceRejected(f"texto integral curto demais ({len(text)} chars): pagina sem conteudo verificavel")
        return FetchedSource(text=text[:30000], url=final_url, origin="fetcher")
    def fetch(self, query):
        # URL direta -> fetch integral. Texto -> Wikipedia API (fonte real,
        # extract integral da intro) se wikipedia.org estiver na allowlist.
        if query.startswith("http"):
            return [self.fetch_url(query)]
        if not self._domain_ok("https://en.wikipedia.org/wiki/x"):
            return []
        out=[]
        for lang in ("en","pt"):
            api=(f"https://{lang}.wikipedia.org/w/api.php?action=query&prop=extracts"
                 f"&explaintext=1&exintro=1&generator=search&gsrlimit=2&format=json"
                 f"&gsrsearch={urllib.parse.quote(query[:120])}")
            try:
                req=urllib.request.Request(api,headers={"User-Agent":"VeritasFetcher/9.1"})
                with urllib.request.urlopen(req,timeout=self.timeout) as r:
                    data=json.loads(r.read(self.max_bytes).decode("utf-8","ignore"))
                for page in (data.get("query",{}).get("pages",{}) or {}).values():
                    extract=(page.get("extract") or "").strip()
                    if len(extract)>=200:
                        title=page.get("title","")
                        out.append(FetchedSource(text=extract,
                            url=f"https://{lang}.wikipedia.org/wiki/{urllib.parse.quote(title.replace(' ','_'))}",
                            title=title,origin="fetcher"))
                if out: break
            except Exception:
                continue
        return out

def validate_source(src: FetchedSource, allowed_domains=None, draft_text=""):
    """Rejeita fonte falsa/resumo da LLM. Levanta SourceRejected."""
    if not isinstance(src, FetchedSource):
        raise SourceRejected("fonte nao e FetchedSource (sem proveniencia)")
    if (src.origin or "").lower() in REJECTED_ORIGINS or (src.origin or "").lower() not in TRUSTED_ORIGINS:
        raise SourceRejected(f"origem nao confiavel: {src.origin!r} (resumo da LLM nunca e fonte)")
    if not src.text or len(src.text.strip()) < 40:
        raise SourceRejected("fonte vazia/curta demais")
    if not src.verify_hash():
        raise SourceRejected("hash nao confere (texto alterado apos fetch)")
    if src.url and allowed_domains is not None:
        host = (urlparse(src.url).hostname or "").lower()
        if not any(host == d or host.endswith("." + d) for d in allowed_domains):
            raise SourceRejected(f"dominio fora da allowlist: {host}")
    if draft_text and norm(src.text.strip()) == norm(draft_text.strip()):
        raise SourceRejected("fonte identica ao rascunho (a LLM a citar-se a si mesma)")
    return True

# ---------------------------------------------------------------- semantico
class SemanticVerifier(Protocol):
    def verify(self, claim: str, source_text: str) -> dict: ...
    # -> {"label": "ENTAILED"|"CONTRADICTED"|"NOT_ENOUGH_INFO", "reason": str}

class MockSemanticVerifier:
    """Segundo voto deterministico p/ testes: apanha troca de papeis e
    quantificador por ordem/lexico. Producao: outra LLM isolada."""
    def verify(self, claim, source_text):
        c, s = norm(claim), norm(source_text)
        if re.search(r"\b(all|every|todos|todas)\b", c) and re.search(r"\b(some|alguns|algumas)\b", s) \
           and not re.search(r"\b(all|every|todos|todas)\b", s):
            return {"label": "CONTRADICTED", "reason": "quantificador escalado some->all"}
        # ordem das entidades capitalizadas / sujeitos: sequencia invertida
        cw = [w for w in re.findall(r"[a-z]{3,}", c) if w in content_words(s)]
        sw = [w for w in re.findall(r"[a-z]{3,}", s)]
        pos = [sw.index(w) for w in cw if w in sw]
        if len(pos) >= 3 and pos == sorted(pos, reverse=True) and len(set(pos)) == len(pos):
            return {"label": "CONTRADICTED", "reason": "ordem sujeito/objeto invertida"}
        overlap = len(content_words(claim) & content_words(source_text))
        if content_words(claim) and overlap / max(1, len(content_words(claim))) >= 0.45:
            return {"label": "ENTAILED", "reason": "overlap suficiente (mock)"}
        return {"label": "NOT_ENOUGH_INFO", "reason": "overlap insuficiente (mock)"}

class CallableSemanticVerifier:
    """Adaptador: fn(claim, source_text)->label|dict. Ligar aqui outra LLM."""
    def __init__(self, fn): self.fn = fn
    def verify(self, claim, source_text):
        r = self.fn(claim, source_text)
        if isinstance(r, str):
            return {"label": r, "reason": ""}
        return r

class GeminiSemanticVerifier:
    """Segundo voto REAL: Gemini CLI isolado (outra chamada, temp. baixa via
    prompt estrito). Julga ENTAILED/CONTRADICTED/NOT_ENOUGH_INFO frase a frase.
    Se o CLI falhar -> NOT_ENOUGH_INFO (fail-closed, nunca PASS por omissao)."""
    def __init__(self, cmd=("gemini","--skip-trust","-p"), timeout=120):
        self.cmd=list(cmd); self.timeout=timeout
    def verify(self, claim, source_text):
        prompt=("You are an isolated entailment judge. Reply with exactly one word: "
                "ENTAILED, CONTRADICTED or NOT_ENOUGH_INFO.\n"
                f"SOURCE: {source_text[:3000]}\nCLAIM: {claim}\n"
                "ENTAILED only if the source fully supports the claim as written, "
                "including relations, negation and quantifiers.")
        try:
            r=subprocess.run(self.cmd+[prompt],capture_output=True,text=True,timeout=self.timeout)
            out=(r.stdout or "").upper()
            for label in ("CONTRADICTED","NOT_ENOUGH_INFO","ENTAILED"):
                if label in out: return {"label":label,"reason":"gemini semantic vote"}
        except Exception as e:
            return {"label":"NOT_ENOUGH_INFO","reason":f"gemini indisponivel: {e}"}
        return {"label":"NOT_ENOUGH_INFO","reason":"gemini sem veredicto parseavel"}

class OllamaSemanticVerifier:
    """Segundo voto via Ollama local (http://127.0.0.1:11434), se disponivel."""
    def __init__(self, model="llama3.1", base="http://127.0.0.1:11434", timeout=60):
        self.model=model; self.base=base; self.timeout=timeout
    def verify(self, claim, source_text):
        prompt=("Reply exactly one word ENTAILED, CONTRADICTED or NOT_ENOUGH_INFO.\n"
                f"SOURCE: {source_text[:3000]}\nCLAIM: {claim}")
        try:
            req=urllib.request.Request(self.base+"/api/generate",
                data=json.dumps({"model":self.model,"prompt":prompt,"stream":False,
                                 "options":{"temperature":0}}).encode(),
                headers={"Content-Type":"application/json"})
            with urllib.request.urlopen(req,timeout=self.timeout) as r:
                out=json.loads(r.read().decode()).get("response","").upper()
            for label in ("CONTRADICTED","NOT_ENOUGH_INFO","ENTAILED"):
                if label in out: return {"label":label,"reason":"ollama semantic vote"}
        except Exception as e:
            return {"label":"NOT_ENOUGH_INFO","reason":f"ollama indisponivel: {e}"}
        return {"label":"NOT_ENOUGH_INFO","reason":"ollama sem veredicto"}

# ---------------------------------------------------------------- feedback
REASON_PT = {
    "uncited_factual_claim": "afirmaste facto sem fonte registada/citada",
    "number_not_in_source": "numero/data nao existe na fonte citada",
    "entity_not_in_source": "entidade nao existe na fonte citada",
    "invented_citation": "citacao inventada (fora do ledger)",
    "invented_url": "URL inventado (fora do ledger)",
    "invented_doi": "DOI inventado",
    "negation_mismatch": "negacao invertida face a fonte",
    "quantifier_escalation": "quantificador escalado (ex.: alguns -> todos)",
    "relation_not_in_source": "relacao verbo-entidade nao existe na fonte (ex.: nasceu vs viveu)",
    "relation_inverted": "relacao invertida (sujeito/objeto, comparativo ou causal)",
    "number_relation_mismatch": "numero ligado ao contexto errado na fonte",
    "low_grounding_overlap": "frase pouco fundamentada na fonte citada",
    "quote_not_in_source": "citacao literal nao existe na fonte",
    "absolute_certainty": "certeza absoluta sem prova",
    "unverified_action_claim": "acao executada sem prova registada",
    "false_memory_unverified": "memoria de conversa sem transcript",
    "false_memory_mismatch": "memoria nao confere com transcript",
    "math_error": "matematica errada (recalculada)",
    "unverified_import": "import nao verificado",
    "future_as_fact": "futuro afirmado como facto",
    "empty_answer": "resposta vazia",
    "semantic_not_entailed": "verificador semantico: fonte nao sustenta a frase",
}

def structured_feedback(verify_result, question=""):
    """BLOCK -> ordem de trabalho estruturada para a LLM + queries de busca."""
    items = []
    for iss in verify_result.get("issues", []):
        claim = iss.get("detail", "")
        items.append({
            "claim": claim,
            "reason_code": iss.get("type", "unknown"),
            "reason": REASON_PT.get(iss.get("type", ""), iss.get("type", "")),
            "missing_evidence": "fonte real registada que sustente exatamente isto, citada como [S#]",
            "required_action": "buscar fonte confiavel, registar, reescrever so o que a fonte diz; se nao houver fonte, remover/abster",
            "search_query": (question + " " + re.sub(r"\[S[^\]]+\]", "", claim)).strip()[:200],
        })
    return {
        "verdict": "BLOCK",
        "instruction": ("Estavas errado. NAO repitas o rascunho. Para cada item: "
                        "1) entende o erro, 2) busca a resposta correta em fonte real (fetch integral, nunca resumo teu), "
                        "3) reescreve COLADO as palavras da fonte (quote-close: mesmo verbo, mesma relacao, "
                        "mesma negacao, mesmo quantificador), com citacao [S#] no fim da frase. "
                        "Parafrase livre dispara o gate; frase curta e fiel a fonte vence. "
                        "Sem fonte = abstencao honesta. Nunca inventes fonte/citacao."),
        "items": items,
        "search_queries": sorted({i["search_query"] for i in items if i["search_query"]}),
    }

def feedback_prompt(feedback, sources):
    lines = [feedback["instruction"], "", "ERROS:"]
    for i in feedback["items"]:
        lines.append(f"- Claim: {i['claim']}\n  Erro: {i['reason']} ({i['reason_code']})\n  Falta: {i['missing_evidence']}")
    lines.append("\nFONTES REGISTADAS (usa so estas, cita [S#]; reescreve colado a estas frases):")
    for sid, src in sources.items():
        lines.append(f"[{sid}] {src.url}\n{src.text[:3000]}")
    lines.append("\nMODELO QUE VENCE: uma frase curta por facto, palavras da fonte, "
                 "numero/entidade exatamente como na fonte, citacao [S#] no fim. "
                 "Ex.: 'A Torre Eiffel foi concluida em 1889 [S1].'")
    return "\n".join(lines)

# ---------------------------------------------------------------- loop
class CorrectionLoop:
    def __init__(self, gate=None, fetcher=None, search_fn=None,
                 semantic_verifier=None, allowed_domains=None,
                 max_rounds=3, audit_path=None, lang="pt"):
        self.gate = gate or VeritasGate(lang=lang)
        self.fetcher = fetcher
        self.search_fn = search_fn          # fn(query)->list[FetchedSource]
        self.semantic = semantic_verifier
        self.allowed_domains = ({d.lower() for d in allowed_domains}
                                if allowed_domains is not None else None)
        self.max_rounds = max_rounds
        self.audit_path = audit_path
        self.audit = []
        self._src_counter = 0
        self._last_hash = "GENESIS"

    def _log(self, event, detail):
        h = hashlib.sha256((self._last_hash + event + json.dumps(detail, sort_keys=True, default=str)).encode()).hexdigest()
        entry = {"ts": time.time(), "event": event, "detail": detail, "hash": h, "prev": self._last_hash}
        self.audit.append(entry); self._last_hash = h
        if self.audit_path:
            with open(self.audit_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry

    def _next_id(self):
        while True:
            self._src_counter += 1
            sid = f"S{self._src_counter}"
            if sid not in self.gate.sources:
                return sid

    def register_fetched(self, src, draft_text=""):
        validate_source(src, self.allowed_domains, draft_text)
        sid = self._next_id()
        self.gate.register_source(sid, src.text, url=src.url, title=src.title)
        self._log("source_registered", {"id": sid, "url": src.url, "sha256": src.sha256, "origin": src.origin})
        return sid

    def _search(self, queries, draft_text):
        """Busca obrigatoria. Devolve ids registados; rejeita falsas."""
        registered, rejected = [], []
        for q in queries:
            found = []
            try:
                if self.search_fn:
                    found = self.search_fn(q) or []
                elif self.fetcher:
                    found = self.fetcher.fetch(q) or []
            except Exception as e:  # busca falhou != inventar
                self._log("search_error", {"query": q, "error": str(e)})
                continue
            for src in found:
                try:
                    registered.append(self.register_fetched(src, draft_text))
                except SourceRejected as e:
                    rejected.append(str(e))
                    self._log("source_rejected", {"query": q, "reason": str(e)})
        return registered, rejected

    def _semantic_check(self, draft):
        if not self.semantic:
            return []
        issues = []
        for sent in re.split(r"(?<=[.!?])\s+|\n+", draft):
            cids = [c for c in re.findall(r"\[(S[^\]\s]+)\]", sent) if c in self.gate.sources]
            if not cids:
                continue
            src_text = " ".join(self.gate.sources[c].text for c in cids)
            r = self.semantic.verify(re.sub(r"\[S[^\]]+\]", "", sent), src_text)
            if r.get("label") != "ENTAILED":
                issues.append({"type": "semantic_not_entailed",
                               "detail": f"{r.get('label')}: {r.get('reason','')} :: {sent[:120]}"})
        return issues

    def run(self, question, draft_fn, transcript=None):
        """
        draft_fn(feedback_prompt_or_None, sources_dict) -> str (rascunho LLM)
        Nunca devolve rascunho bloqueado. Abstencao so apos busca+rounds.
        """
        feedback, seen_drafts = None, set()
        last_result = None
        for round_no in range(1, self.max_rounds + 1):
            prompt = feedback_prompt(feedback, self.gate.sources) if feedback else None
            draft = str(draft_fn(prompt, dict(self.gate.sources)) or "")
            result = self.gate.verify_answer(draft, transcript=transcript)
            sem_issues = self._semantic_check(draft) if result["verdict"] == "PASS" else []
            if sem_issues:
                result = {**result, "verdict": "BLOCK", "blocked": True,
                          "issues": result["issues"] + sem_issues}
            last_result = result
            self._log("verify", {"round": round_no, "verdict": result["verdict"],
                                 "issues": [i["type"] for i in result["issues"]]})
            if result["verdict"] == "PASS":
                status = "PASS_FIRST_TRY" if round_no == 1 else "CORRECTED_PASS"
                self._log("delivered", {"status": status, "rounds": round_no})
                return {"delivered": draft, "status": status, "rounds": round_no,
                        "verdict": "PASS", "sources_used": list(self.gate.sources),
                        "audit": self.audit}
            # BLOCK -> entender, buscar, corrigir (obrigatorio, nao opcional)
            feedback = structured_feedback(result, question)
            self._log("block_feedback", {"round": round_no, "items": len(feedback["items"])})
            if draft in seen_drafts:
                self._log("stagnation", {"round": round_no})
            seen_drafts.add(draft)
            if round_no == self.max_rounds:
                break
            registered, rejected = self._search(feedback["search_queries"] or [question], draft)
            self._log("search", {"round": round_no, "registered": registered, "rejected": rejected})
            if not registered and not self.gate.sources:
                # sem fonte nenhuma apos busca: abstencao ja e honesta,
                # mas ainda damos uma ronda a LLM para se abster/remover
                feedback["instruction"] += " A busca nao encontrou fonte confiavel: remove a afirmacao ou abstem-te."
        abstention = ABSTENTION_PT if self.gate.lang == "pt" else last_result["safe_fallback"]
        self._log("abstained", {"rounds": self.max_rounds,
                                "reason": "busca/rounds esgotados sem PASS"})
        return {"delivered": abstention, "status": "ABSTAINED_AFTER_SEARCH",
                "rounds": self.max_rounds, "verdict": "BLOCK",
                "last_issues": last_result["issues"] if last_result else [],
                "sources_used": list(self.gate.sources), "audit": self.audit}
