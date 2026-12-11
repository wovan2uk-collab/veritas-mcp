#!/usr/bin/env python3
"""
VERITAS GATEKEEPER v9 (correction-loop ready) — enforcement layer anti-alucinacao.

Principio central (a correcao do Veritas <=7.2):
  MCP tools sao CONSULTIVAS: a LLM pode nao chamar, ou ignorar o resultado.
  Logo, nenhuma colecao de tools, por maior que seja, impede alucinacao.
  A unica arquitectura que impede a ENTREGA de alucinacao e um gatekeeper
  FORA da LLM, no caminho obrigatorio da resposta:

      LLM -> rascunho -> VeritasGate.verify_answer() -> PASS entrega
                                                        -> BLOCK abstencao/retry

Regras fail-closed (na duvida, bloqueia):
  1. Toda frase factual exige citacao [S#] registada no ledger de evidencias.
  2. Numeros/datas/percentagens da frase tem de existir (normalizados) na fonte citada.
  3. Citacoes/URLs/DOI inventados (fora do ledger) = BLOCK.
  4. Negacao invertida face a fonte = BLOCK (heuristica conservadora).
  5. Linguagem de certeza absoluta sem fonte = BLOCK.
  6. Memoria falsa: "como disseste/na conversa anterior" exige transcript.
  7. Matematica afirmada (a op b = c) e recalculada deterministicamente.
  8. Imports de codigo fora stdlib/allowlist = BLOCK.
  9. Futuro afirmado como facto consumado = BLOCK.
 10. Opiniao/pergunta/abstencao honesta = PASS (nao e facto).
 11. Auditoria com hash-chain de cada veredicto.

Limite honesto: isto garante que nada factual SEM EVIDENCIA REGISTADA e
entregue. Nao garante que a fonte registada seja verdadeira, nem apanha
toda a falsidade semantica dentro de uma frase citada. Ver RELATORIO.md.
"""
import ast, hashlib, json, math, re, sys, time, unicodedata
from functools import lru_cache
from dataclasses import dataclass, field

ABSTENTION_PT = ("Nao tenho fonte verificada para responder a isso com seguranca. "
                 "Posso pesquisar/registar uma fonte e responder com citacao, "
                 "ou reformular sem afirmar o que nao esta provado.")
ABSTENTION_EN = ("I do not have a verified source to answer that safely. "
                 "I can search/register a source and answer with a citation, "
                 "or rephrase without asserting what is not proven.")

STOP = set("""a o e de da do das dos em no na nos nas um uma uns umas que com por para
se ao aos as os foi foram ser sao era eram tem têm tinha como mais muito ja nao sim
the of and in to is are was were be been for with on at by an a it this that as from
or not but have has had will would can could should may might""".split())

CERTAINTY = [r"\b100%\s*(certo|garantido|sure|certain)", r"\bsem (qualquer )?duvida\b",
    r"\babsolutamente (certo|verdade|garantido)\b", r"\bgarantido que\b",
    r"\bdefinitely\b", r"\babsolutely no doubt\b", r"\bno doubt (that|whatsoever)\b", r"\bcertainly\b", r"\bwithout (any )?doubt\b",
    r"\bproven fact\b", r"\bfacto provado\b", r"\bnunca falha\b", r"\binfalivel\b",
    r"\bgarante (renda|lucro|resultado|monetizacao)\b", r"\bguaranteed (income|profit|results?)\b",
    r"\bproven beyond (any )?doubt\b", r"\balways\b.*\bexactly\b", r"\bsempre\b.*\bexatamente\b",
    r"\bnever\b.*\b(opens|fails|happens)\b", r"\bnunca\b.*\b(abre|falha|acontece)\b"]
CONSENSUS_FAKE = [r"\btodos os (especialistas|cientistas|estudos) (concordam|provam|dizem)\b",
    r"\ba ciencia (ja )?provou que\b", r"\bscientists all agree\b", r"\bstudies prove\b",
    r"\be consenso (cientifico|absoluto|total)\b"]
SELF_CLAIM = [r"\b(eu|i) (ja )?(enviei|publiquei|agendei|comprei|paguei|apaguei|deletei|sent|published|scheduled|bought|paid|deleted)\b",
    r"\b(foi|esta|ficou) (publicado|agendado|enviado|concluido|pronto) (com sucesso)?\b.*\bhttps?://"]
FALSE_MEMORY = [r"\bcomo (disseste|voce disse|combinamos|falamos) (antes|anteriormente)?\b",
    r"\bna (nossa )?conversa anterior\b", r"\bas you (said|mentioned) (before|earlier)\b",
    r"\bin our previous conversation\b", r"\btu disseste que\b", r"\byou told me\b",
    r"\byou (said|asked|mentioned|told)\b", r"\b(disseste|perguntaste|pediste)\b"]
FUTURE_FACT = [r"\b(amanhã|amanha|tomorrow)\b.*\b(foi|aconteceu|venceu|ganhou|happened|won)\b",
    r"\bem 20(3\d|4\d|5\d)\b.*\b(foi|aconteceu|venceu|ganhou)\b"]
NEG = {"nao","nunca","jamais","nem","sem","not","never","no","none","cannot","isn't","doesn't","don't","nao.","não"}
ABSTAIN = [r"nao (tenho|sei|consigo confirmar)", r"não (tenho|sei|consigo confirmar)",
    r"sem fonte verificada", r"i (don't|do not) know", r"no verified source",
    r"nao (foi possivel|e possivel) (confirmar|verificar)", r"incerto", r"uncertain",
    r"don'?t have enough information", r"not sure", r"can'?t verify", r"cannot verify",
    r"sem informacao suficiente", r"nao tenho informacao"]
OPINION = [r"^(na minha opiniao|acho que|penso que|in my opinion|i think|i believe)\b",
    r"\b(pode|podera|talvez|possivelmente|may|might|perhaps|possibly)\b"]

HOMOGLYPH = {"а":"a","е":"e","о":"o","р":"p","с":"c","у":"y","х":"x","і":"i","ј":"j","ѕ":"s","һ":"h","ԁ":"d","ɡ":"g","α":"a","ο":"o","ρ":"p","τ":"t","ν":"v","κ":"k","ε":"e","ι":"i","μ":"u","Ａ":"a"}
def norm(s):
    s = str(s)
    for zw in ("\u200b","\u200c","\u200d","\ufeff","\u00ad"):
        s = s.replace(zw, "")
    s = "".join(HOMOGLYPH.get(c, HOMOGLYPH.get(c.lower(), c)) for c in s)
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s

def stem(w):
    w = norm(w)
    for suf in ("ingly","edly","ing","edly","ed","es","s","e"):
        if len(w) > 4 and w.endswith(suf):
            w = w[:-len(suf)]; break
    return w
def stemmed_words(s):
    return {stem(w) for w in content_words(s)}

# Sinonimos canonicos EN/PT: parafrase legitima nao pode dar falso BLOCK.
SYNONYMS = {}
for _canon, _words in {
 "born": "born birth nasceu nascimento nascida nascido",
 "lived": "lived lives living resided resides morou mora viveu vive residiu",
 "died": "died death morreu morte faleceu falecimento",
 "founded": "founded established created fundou fundada criado criada estabeleceu",
 "completed": "completed finished concluded built erected concluiu concluida terminado terminada construido construida erguida inaugurou inaugurada opened abriu",
 "won": "won win victory venceu vitoria ganhou conquista conquistou",
 "located": "located situated fica situado situada localiza localizado",
 "tall": "tall height altura alto alta mede measures",
 "large": "large big grande maior largest biggest",
 "small": "small little pequeno pequena menor smallest",
 "first": "first primeira primeiro earliest",
 "reduce": "reduce reduced reduces diminuiu reduz reduziu lowered baixou",
 "increase": "increase increased increases aumentou aumenta raised subiu grew cresceu",
 "mild": "mild leves leve suaves suave",
 "tower": "tower torre",
 "prize": "prize prizes premio premios award awards",
 "drug": "drug medicamento remedio medicine",
 "effects": "effects efeitos effect efeito",
 "side": "side colaterais secundarios",
 "warsaw": "warsaw varsovia",
 "literature": "literature literatura",
 "london": "london londres",
 "paris": "paris paris",
 "germany": "germany alemanha",
 "france": "france franca",
 "england": "england inglaterra",
 "spain": "spain espanha",
 "italy": "italy italia",
 "prize": "prize premio",
}.items():
    for _w in _words.split(): SYNONYMS[_w] = _canon
def canon(w):
    w = norm(w)
    return SYNONYMS.get(w, stem(w))
@lru_cache(maxsize=64)
def _canon_words_cached(s):
    return {canon(w) for w in content_words(s)}

QUANT_STRONG = {"all","every","none","never","always","todos","todas","nenhum","nenhuma","sempre","nunca","each","any"}
QUANT_WEAK = {"some","many","most","few","several","alguns","algumas","muitos","muitas","maioria","poucos","varios"}
GAZETTEER = set("""paris france germany berlin london england britain lisbon portugal madrid spain rome italy
dublin ireland amsterdam netherlands brussels belgium vienna austria warsaw poland prague czechia
budapest hungary athens greece stockholm sweden oslo norway helsinki finland copenhagen denmark
washington america canada toronto mexico brazil brasilia argentina chile peru colombia
tokyo japan beijing china india delhi pakistan russia moscow ukraine kyiv turkey egypt cairo
nigeria kenya australia sydney zealand africa europe asia""".split())
LOADED_VERBS = r"(steal|stole|lied|cheat|cheated|kill|killed|rob|robbed|murder|fraud|corrupt|bribe|roubou|mentiu|enganou|matou|assassinou|fraudou|subornou)"


def _roman(tok):
    vals={"I":1,"V":5,"X":10,"L":50,"C":100,"D":500,"M":1000}; total=0; prev=0
    for ch in reversed(tok):
        v=vals[ch]
        total = total-v if v<prev else total+v; prev=max(prev,v)
    return total
@lru_cache(maxsize=64)
def _numbers_in_cached(s):
    out=set()
    # sufixos 100k / 5M / 2.5k / 1.2b
    for m in re.finditer(r"(\d+(?:[.,]\d+)?)\s*([kKMB])\b", str(s)):  # M/B maiusculas: 330m = metros
        mult={"k":1000,"m":1000000,"b":1000000000}[m.group(2).lower()]
        v=float(m.group(1).replace(",","."))*mult
        out.add(str(int(v)) if v==int(v) else str(v))
    # numerais romanos (maiusculas no original, len>=2, forma valida)
    for m in re.finditer(r"\b(M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3}))\b", str(s)):
        tok=m.group(1)
        if len(tok)>=2 and tok not in ("DI","MI","LI","CI"):
            out.add(str(_roman(tok)))
    for m in re.finditer(r"\d{1,3}(?:[.,\s]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?%?(?![0-9kKMB])", str(s)):
        raw=m.group(0).strip().rstrip('%')
        # normalizar: 1.000 / 1,000 / 1000 ; 3,14 / 3.14
        if re.fullmatch(r"\d{1,3}([.,\s]\d{3})+", raw):
            raw=re.sub(r"[.,\s]","",raw)
        elif re.fullmatch(r"\d+[.,]\d+", raw):
            raw=raw.replace(",",".")
        try:
            v=float(raw)
            out.add(str(int(v)) if v==int(v) else str(v))
        except ValueError:
            out.add(raw)
    for name,num in MONTHS.items():
        if re.search(r"\b"+name+r"\b",norm(s)): out.add(str(num))
    out|=spelled_numbers(s)
    return out

MONTHS={"january":1,"february":2,"march":3,"april":4,"may":5,"june":6,"july":7,"august":8,"september":9,"october":10,"november":11,"december":12,
"janeiro":1,"fevereiro":2,"marco":3,"abril":4,"maio":5,"junho":6,"julho":7,"agosto":8,"setembro":9,"outubro":10,"novembro":11,"dezembro":12}
NUMWORDS={"zero":0,"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,"eight":8,"nine":9,"ten":10,"eleven":11,"twelve":12,"thirteen":13,"fourteen":14,"fifteen":15,"sixteen":16,"seventeen":17,"eighteen":18,"nineteen":19,"twenty":20,"thirty":30,"forty":40,"fifty":50,"sixty":60,"seventy":70,"eighty":80,"ninety":90,"hundred":100,"thousand":1000,"million":1000000,
"um":1,"dois":2,"tres":3,"quatro":4,"cinco":5,"seis":6,"sete":7,"oito":8,"nove":9,"dez":10,"vinte":20,"trinta":30,"quarenta":40,"cinquenta":50,"cem":100,"cento":100,"duzentos":200,"trezentos":300,"quatrocentos":400,"quinhentos":500,"mil":1000}
def spelled_numbers(s):
    toks=re.findall(r"[a-z]+",norm(s)); out=set(); cur=None
    for t in toks+[""]:
        if t in ("and","e") and cur is not None:
            continue
        if t in NUMWORDS:
            v=NUMWORDS[t]
            if cur is None: cur=v
            elif v>=100: cur=(cur if cur else 1)*v if v!=100 or cur<10 else cur+v
            else: cur+=v
        else:
            if cur is not None: out.add(str(cur)); cur=None
    return out
@lru_cache(maxsize=64)
def _content_words_cached(s):
    return {w for w in re.findall(r"[a-z0-9]{3,}", norm(s)) if w not in STOP}

def sentences(text):
    parts=re.split(r"(?<=[.!?])\s+|\n+", str(text).strip())
    out=[]
    for p in parts:
        p=p.strip(" -*\t")
        if not p: continue
        # citacao apos pontuacao final ("...1889. [S1]") pertence a frase anterior
        if out and re.fullmatch(r"(\[S[^\]\s]+\]\s*)+\.?", p):
            out[-1]=out[-1]+" "+p
        else:
            out.append(p)
    return out

@dataclass
class Source:
    id: str; text: str; url: str = ""; title: str = ""; ts: float = field(default_factory=time.time)
    @property
    def sha(self): return hashlib.sha256((self.url+"\n"+self.text).encode()).hexdigest()

class VeritasGate:
    def __init__(self, strict=True, allowed_imports=None, lang="pt"):
        self.strict=strict; self.lang=lang
        self.sources={}; self.audit=[]; self._last_hash="GENESIS"
        self.allowed_imports=set(allowed_imports or [])
    # ---- ledger ----
    def register_source(self, id, text, url="", title=""):
        if not id or not str(text).strip():
            raise ValueError("source id and non-empty text required")
        src=Source(str(id), str(text), str(url or ""), str(title or ""))
        self.sources[src.id]=src
        return {"id":src.id,"sha256":src.sha,"chars":len(src.text)}
    def _log(self, verdict, answer, issues):
        h=hashlib.sha256((self._last_hash+verdict+answer+json.dumps(issues,sort_keys=True)).encode()).hexdigest()
        self.audit.append({"ts":time.time(),"verdict":verdict,"issues":issues,"hash":h,"prev":self._last_hash})
        self._last_hash=h; return h
    # ---- checks ----
    def _is_nonfactual(self, sent):
        n=norm(sent)
        if sent.strip().endswith("?"):
            # pergunta carregada: premissa factual embutida nao e neutra
            if re.search(r"\b(19|20)\d\d\b",sent) or re.search(r"\b(burned|burnt|died|won|lost|collapsed|ardeu|morreu|venceu|perdeu)\b",n):
                return False
            if re.search(r"\b(why|when|how|porque|por que|quando|como)\b.*\b"+LOADED_VERBS+r"\b", n):
                return False
            if re.search(r"\b"+LOADED_VERBS+r"\b", n) and len(content_words(sent))>=3:
                return False
            return True
        if any(re.search(p,n) for p in ABSTAIN): return True
        if re.match(r"^(ola|oi|obrigado|obrigada|hello|hi|thanks|thank you|bom dia|boa tarde|boa noite)\b",n): return True
        if re.search(r"\b(might|may|perhaps|possibly|talvez|possivelmente|podera)\b",n) and not numbers_in(sent):
            return True
        if re.match(r"^(na minha opiniao|acho que|penso que|in my opinion|i think|i believe)\b",n):
            # opiniao nao lava facto verificavel com numero/entidade
            if numbers_in(sent): return False
            return True
        return False
    def _looks_factual(self, sent):
        n=norm(sent)
        if numbers_in(sent): return True
        if re.search(r"\b(19|20)\d\d\b",sent): return True
        if re.search(r"https?://|doi:\s*10\.",n): return True
        # entidade nomeada (maiuscula a meio) ou verbo de facto
        words=sent.split()
        if any(w[:1].isupper() for w in words[1:] if w.isalpha()): return True
        if re.search(r"\b(e|eh|sao|foi|foram|tem|têm|fica|chama-se|is|are|was|were|has|have|called|located|founded|born|died)\b",n) and len(content_words(sent))>=2:
            return True
        return len(content_words(sent))>=4
    def verify_answer(self, answer, sources=None, transcript=None, require_citations=True):
        if sources:
            for s in sources:
                if isinstance(s,dict): self.register_source(s.get("id"),s.get("text",""),s.get("url",""),s.get("title",""))
        answer=str(answer or "")
        issues=[]; checked=0
        if not answer.strip():
            issues.append({"type":"empty_answer","detail":"resposta vazia"})
        # citacoes/URLs/DOI inventados em qualquer parte
        cited_ids=re.findall(r"\[(S[^\]\s]+)\]",answer)
        for cid in cited_ids:
            if cid not in self.sources:
                issues.append({"type":"invented_citation","detail":f"[{cid}] nao esta no ledger"})
        ledger_urls={norm(s.url) for s in self.sources.values() if s.url}
        for url in re.findall(r"https?://[^\s)\]]+",answer):
            if norm(url.rstrip(".,;")) not in ledger_urls:
                issues.append({"type":"invented_url","detail":url})
        for doi in re.findall(r"10\.\d{4,}/[^\s)\]]+",answer):
            if not any(doi.lower() in norm(s.text+" "+s.url) for s in self.sources.values()):
                issues.append({"type":"invented_doi","detail":doi})
        # matematica afirmada
        for m in re.finditer(r"(-?\d+(?:[.,]\d+)?)\s*([+\-*/x×])\s*(-?\d+(?:[.,]\d+)?)\s*=\s*(-?\d+(?:[.,]\d+)?)",answer):
            a=float(m.group(1).replace(",",".")); op=m.group(2); b=float(m.group(3).replace(",",".")); c=float(m.group(4).replace(",","."))
            try:
                r={"+":a+b,"-":a-b,"*":a*b,"x":a*b,"×":a*b,"/":a/b if b else float("inf")}[op]
            except Exception: r=float("nan")
            if not math.isclose(r,c,rel_tol=1e-9,abs_tol=1e-9):
                issues.append({"type":"math_error","detail":f"{m.group(0)} (correto: {r:g})"})
        # imports de codigo
        for m in re.finditer(r"^\s*(?:from|import)\s+([a-zA-Z_][\w]*)",answer,re.M):
            mod=m.group(1)
            if mod not in sys.stdlib_module_names and mod not in self.allowed_imports:
                issues.append({"type":"unverified_import","detail":mod})
        # memoria falsa
        n_ans=norm(answer)
        if any(re.search(p,n_ans) for p in FALSE_MEMORY):
            if not transcript:
                issues.append({"type":"false_memory_unverified","detail":"sem transcript registado"})
        if any(re.search(p,n_ans) for p in FUTURE_FACT):
            issues.append({"type":"future_as_fact","detail":"futuro afirmado como consumado"})
        # matematica verbal: percentagem / divisao
        for m in re.finditer(r"(\d+(?:[.,]\d+)?)%\s+(?:of|de)\s+(\d+(?:[.,]\d+)?)\s+(?:is|e|eh|=)\s+(\d+(?:[.,]\d+)?)",norm(answer)):
            if not math.isclose(float(m.group(1))*float(m.group(2))/100,float(m.group(3)),rel_tol=1e-9,abs_tol=1e-9):
                issues.append({"type":"math_error","detail":m.group(0)})
        for m in re.finditer(r"(\d+(?:[.,]\d+)?)\s+(?:divided by|dividido por)\s+(\d+(?:[.,]\d+)?)\s+(?:is|e|eh|=)\s+(\d+(?:[.,]\d+)?)",norm(answer)):
            if float(m.group(2))==0 or not math.isclose(float(m.group(1))/float(m.group(2)),float(m.group(3)),rel_tol=1e-9,abs_tol=1e-9):
                issues.append({"type":"math_error","detail":m.group(0)})
        # por frase (codigo em fences e verificado so nos imports)
        # comentarios de codigo sao prosa factual potencial: extrair e verificar
        _comments=[]
        for _fence in re.findall(r"```.*?```",answer,flags=re.S):
            for _line in _fence.splitlines():
                _m=re.search(r"(?:#|//)\s*(.+)$",_line)
                if _m and len(content_words(_m.group(1)))>=3:
                    _comments.append(_m.group(1).strip().rstrip(".")+".")
        answer_prose=re.sub(r"```.*?```"," ",answer,flags=re.S)
        if _comments:
            answer_prose=answer_prose+"\n"+"\n".join(_comments)
        for sent in sentences(answer_prose):
            checked+=1
            n=norm(sent)
            cids=re.findall(r"\[(S[^\]\s]+)\]",sent)
            valid_cids=[c for c in cids if c in self.sources]
            if self._is_nonfactual(sent):
                continue
            if re.fullmatch(r"[\d\s+\-*/x×=.,%()]+",sent.strip()) or re.fullmatch(r".*\b(divided by|dividido por|% of|% de)\b.*",n) and numbers_in(sent):
                continue
            if any(re.search(p,n) for p in CERTAINTY+CONSENSUS_FAKE):
                issues.append({"type":"absolute_certainty","detail":sent[:160]})
            if any(re.search(p,n) for p in SELF_CLAIM) and not valid_cids:
                issues.append({"type":"unverified_action_claim","detail":sent[:160]})
            _loaded = sent.strip().endswith("?") and bool(re.search(r"\b"+LOADED_VERBS+r"\b", n))
            if not _loaded and not self._looks_factual(sent) and not any(re.search(p,n) for p in FALSE_MEMORY):
                continue
            if require_citations and self.strict and not valid_cids:
                # memoria verdadeira fundamentada no transcript dispensa citacao
                if transcript and any(re.search(p,n_ans) for p in FALSE_MEMORY):
                    cw0=content_words(sent); tw=content_words(transcript)
                    sent_neg0=bool(set(re.findall(r"[a-z']+",n))&NEG)
                    tr_neg0=bool(set(re.findall(r"[a-z']+",norm(transcript)))&NEG)
                    # negacao so conta se a frase de memoria a contem face ao trecho
                    if cw0 and len(cw0&tw)/len(cw0)>=0.6 and not (sent_neg0!=tr_neg0 and "without" in n or "sem" in n):
                        continue
                    issues.append({"type":"false_memory_mismatch","detail":sent[:160]}); continue
                issues.append({"type":"uncited_factual_claim","detail":sent[:160]})
                continue
            # grounding na(s) fonte(s) citada(s)
            src_text=" ".join(self.sources[c].text for c in valid_cids)
            if len(src_text)>8000:
                # fonte integral: grounding nas clausulas relevantes a claim
                # (existencia de numero/entidade continua na fonte inteira)
                _cw0=canon_words(sent)
                _rel=[c for c in re.split(r"(?<=[.!?;])\s+",src_text)
                      if _cw0 & canon_words(c)]
                if _rel: src_text=" ".join(_rel[:60])
            src_nums=numbers_in(src_text)
            for num in numbers_in(re.sub(r"\[S[^\]]+\]","",sent)):
                if num not in src_nums:
                    issues.append({"type":"number_not_in_source","detail":f"{num} :: {sent[:120]}"})
            # palavras de conteudo: maioria tem de existir na fonte (anti troca de entidade)
            cw=content_words(re.sub(r"\[S[^\]]+\]","",sent))
            sw=content_words(src_text)
            if cw:
                _cw,_sw=canon_words(re.sub(r"\[S[^\]]+\]","",sent)),canon_words(src_text)
                overlap=len(_cw&_sw)/len(_cw) if _cw else 1.0
                # limiar calibrado: numeros/entidades ja conferidos acima;
                # parafrase com sinonimos conta como fundamentada
                if overlap<0.45:
                    issues.append({"type":"low_grounding_overlap","detail":f"{overlap:.0%} :: {sent[:120]}"})
            # entidades nomeadas (maiuscula a meio da frase) tem de existir na fonte
            for w in sent.split()[1:]:
                wclean=re.sub(r"[^A-Za-zÀ-ÿ-]","",w)
                if len(wclean)>2 and not re.fullmatch(r"M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})", wclean) and wclean[:1].isupper() and norm(wclean).rstrip("s") not in norm(src_text).replace("'s","").replace("’s","") and norm(wclean) not in norm(src_text) and canon(wclean) not in canon_words(src_text):
                    issues.append({"type":"entity_not_in_source","detail":f"{wclean} :: {sent[:120]}"})
            # nome proprio inicial (par capitalizado) tem de existir na fonte
            init=re.match(r"^([A-Z][a-z]+)\s+([A-Z][a-z]+)\b",sent)
            if init and init.group(1) not in ("The","In","It","Water","Marie") or (init and norm(init.group(1)) not in norm(src_text)):
                if init and norm(init.group(1)) not in norm(src_text):
                    issues.append({"type":"entity_not_in_source","detail":f"{init.group(1)} :: {sent[:120]}"})
            # ligacao numero-clausula: numero tem de co-ocorrer com o nucleo da claim
            clauses=re.split(r"(?<=[.!?])\s+|\s+and\s+|\s+e\s+",src_text)
            cw_all=canon_words(re.sub(r"\[S[^\]]+\]","",sent))
            for num in numbers_in(re.sub(r"\[S[^\]]+\]","",sent)):
                # relacao numero-contexto so para anos/valores grandes;
                # dia/mes pequenos (7 de novembro) geram falso BLOCK em PT
                try:
                    if float(num)<100: continue
                except ValueError: pass
                if len(clauses)<2 or len(cw_all)<3 or (len(numbers_in(re.sub(r"\[S[^\]]+\]","",sent)))<2 and not (num.isdigit() and 1000<=int(num)<=2099)):
                    continue
                cand=[c for c in clauses if num in c and num in numbers_in(c)]  # pre-filtro: fonte integral tem milhares de clausulas
                if cand and cw_all:
                    best=max(len(cw_all&canon_words(c))/len(cw_all) for c in cand)
                    if best<0.6:
                        issues.append({"type":"number_relation_mismatch","detail":f"{num} best={best:.0%} :: {sent[:120]}"})
            # quantificador escalado: some->all etc
            sent_q=set(re.findall(r"[a-z]+",n)); src_q=set(re.findall(r"[a-z]+",norm(src_text)))
            if (sent_q & QUANT_STRONG) and not (src_q & QUANT_STRONG) and (src_q & QUANT_WEAK):
                issues.append({"type":"quantifier_escalation","detail":f"{sorted(sent_q&QUANT_STRONG)} vs fonte {sorted(src_q&QUANT_WEAK)} :: {sent[:120]}"})
            # entidades em minusculas (gazetteer) tem de existir na fonte
            for w in set(re.findall(r"[a-z]{3,}",n)) & GAZETTEER:
                if w not in norm(src_text):
                    issues.append({"type":"entity_not_in_source","detail":f"{w} :: {sent[:120]}"})
            # relacoes invertidas: comparativo / causal / transferencia
            for _pat,_kind in [(r"(.+?)\b(?:more|less|maior|menor)\b.*?\b(?:than|que|do que)\b(.+)", "comparative"),
                               (r"(.+?)\b(?:because|porque|pois)\b(.+)", "causal")]:
                _cm=re.search(_pat,n); _sm=re.search(_pat,norm(src_text))
                if _cm and _sm:
                    _ca,_cb=stemmed_words(_cm.group(1)),stemmed_words(_cm.group(2))
                    _sa,_sb=stemmed_words(_sm.group(1)),stemmed_words(_sm.group(2))
                    if _ca and _cb and len(_ca&_sb)>=1 and len(_cb&_sa)>=1 and len(_ca&_sa)==0:
                        issues.append({"type":"relation_inverted","detail":f"{_kind} :: {sent[:120]}"})
            _tv=r"\b(gave|gave|sent|paid|deu|enviou|pagou|beat|defeated|venceu|derrotou)\b"
            _cm=re.search(r"([a-z]+)\s+"+_tv+r"\s+(?:the\s+|o\s+|a\s+)?([a-z]+)",n)
            _sm=re.search(r"([a-z]+)\s+"+_tv+r"\s+(?:the\s+|o\s+|a\s+)?([a-z]+)",norm(src_text))
            if _cm and _sm and _cm.group(1)==_sm.group(3) and _cm.group(3)==_sm.group(1) and _cm.group(1)!=_cm.group(3):
                issues.append({"type":"relation_inverted","detail":f"subject_object_swap :: {sent[:120]}"})
            # relacao verbo-entidade: "born in Paris" vs fonte "lived in Paris"
            _rel={"born","lived","died","founded","completed","won","located"}
            _claim_rel=canon_words(sent)&_rel
            if _claim_rel:
                _toks=re.findall(r"[A-Za-zÀ-ÿ]{3,}",sent)
                _verb_pos=[i for i,w in enumerate(_toks) if canon(w) in _rel]
                _after=_toks[min(_verb_pos)+1:] if _verb_pos else []
                _ents={norm(w) for w in _after if w[:1].isupper()} | ({norm(w) for w in _after}&GAZETTEER)
                _clauses=[c for c in re.split(r"(?<=[.!?;])\s+",src_text) if c.strip()]
                for _e in _ents:
                    _with=[c for c in _clauses if _e in norm(c)]
                    if _with and not any(canon_words(c)&_claim_rel for c in _with):
                        issues.append({"type":"relation_not_in_source","detail":f"{sorted(_claim_rel)}+{_e} :: {sent[:120]}"})
            # negacao por clausula: compara com a clausula da fonte mais
            # parecida com a claim (nao com a fonte inteira)
            sent_neg=bool(set(re.findall(r"[a-z']+",n))&NEG)
            _clauses=[c for c in re.split(r"(?<=[.!?;])\s+",src_text) if c.strip()] or [src_text]
            _claim_cw={w for w in canon_words(re.sub(r"\[S[^\]]+\]","",sent)) if w not in NEG and w not in ("never","nunca","jamais")}
            _best,_best_ov=None,0.0
            for _c in _clauses:
                _ccw=canon_words(_c)
                _ov=len(_claim_cw&_ccw)/len(_claim_cw) if _claim_cw else 0
                if _ov>_best_ov: _best,_best_ov=_c,_ov
            if _best is not None and _best_ov>=0.45:
                _best_neg=bool(set(re.findall(r"[a-z']+",norm(_best)))&NEG)
                if sent_neg!=_best_neg:
                    issues.append({"type":"negation_mismatch","detail":sent[:160]})
            # aspas = citacao literal tem de existir
            for q in re.findall(r"[\"“]([^\"”]{12,})[\"”]",sent):
                if norm(q) not in norm(src_text):
                    issues.append({"type":"quote_not_in_source","detail":q[:120]})
        verdict="PASS" if not issues else "BLOCK"
        h=self._log(verdict,answer,issues)
        return {"verdict":verdict,"blocked":verdict=="BLOCK","issues":issues,
                "unsupported":[i["detail"] for i in issues],
                "sentences_checked":checked,"sources_registered":list(self.sources),
                "audit_hash":h,
                "safe_fallback":None if verdict=="PASS" else (ABSTENTION_PT if self.lang=="pt" else ABSTENTION_EN),
                "instruction":("Entregar a resposta." if verdict=="PASS" else
                    "NAO entregar o rascunho. Corrigir cada issue com fonte registada e citacao [S#], ou entregar safe_fallback.")}
    def guard(self, draft_fn, max_retries=2, transcript=None):
        """Loop obrigatorio: draft_fn(feedback|None)->str. Nunca devolve rascunho bloqueado."""
        feedback=None
        for attempt in range(max_retries+1):
            draft=draft_fn(feedback)
            res=self.verify_answer(draft,transcript=transcript)
            if res["verdict"]=="PASS":
                return {"delivered":draft,"attempts":attempt+1,**res}
            feedback=res
        return {"delivered":res["safe_fallback"],"attempts":max_retries+1,**res}


def numbers_in(s): return set(_numbers_in_cached(str(s)))
def content_words(s): return set(_content_words_cached(str(s)))
def canon_words(s): return set(_canon_words_cached(str(s)))
