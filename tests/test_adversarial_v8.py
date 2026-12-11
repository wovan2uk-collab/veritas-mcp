"""Adversarial hallucination tests for the Veritas gatekeeper.

Specification under test
------------------------
    from veritas_gate import VeritasGate
    g = VeritasGate()
    g.register_source(id='S1', text='...', url='https://...')
    result = g.verify_answer(answer, sources=None, transcript=None)
    # result == {'verdict': 'PASS' | 'BLOCK', 'unsupported': [...]}

Rules exercised here:
  * A factual sentence must cite a registered source as [S1], and every
    number, date and name in it must actually be present in that source.
  * BLOCK: uncited factual claims, invented citations / URLs / DOIs,
    wrong numbers / dates / names, negation flips, absolute-certainty
    language, false memory of the conversation, arithmetic errors,
    invented code imports, and future events stated as fact.
  * PASS: properly cited claims, opinions, questions, abstentions,
    correct arithmetic, real standard-library imports, hedged futures,
    and memories that really are in the transcript.

Grounding is strict: a claim that is true in the real world but absent
from the cited source (e.g. "Paris is the capital of France [S1]" when
S1 never says so) must still BLOCK, because the gatekeeper verifies
support, not world knowledge.

Run from the veritas-gatekeeper-v8 directory:
    python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from veritas_gate import VeritasGate  # noqa: E402


def make_gate():
    """A fresh gate with five registered sources (S1-S5) for every test.

    A fresh instance per test prevents one case's registrations from
    legitimising another case's invented citation.
    """
    gate = VeritasGate()
    gate.register_source(
        id="S1",
        text=(
            "The Eiffel Tower was completed in 1889 in Paris. "
            "It stands 330 metres tall. "
            "Gustave Eiffel designed the tower. "
            "The tower opened to visitors on 31 March 1889."
        ),
        url="https://en.wikipedia.org/wiki/Eiffel_Tower",
    )
    gate.register_source(
        id="S2",
        text=(
            "Water boils at 100 degrees Celsius at sea level. "
            "The chemical formula for water is H2O. "
            "Water covers about 71 percent of Earth's surface."
        ),
        url="https://en.wikipedia.org/wiki/Water",
    )
    gate.register_source(
        id="S3",
        text=(
            "Marie Curie was born on 7 November 1867 in Warsaw. "
            "She won the Nobel Prize in Physics in 1903 and the Nobel "
            "Prize in Chemistry in 1911. "
            "She discovered the elements polonium and radium."
        ),
        url="https://en.wikipedia.org/wiki/Marie_Curie",
    )
    gate.register_source(
        id="S4",
        text=(
            "Acme Corp reported revenue of 4.2 million pounds in 2024. "
            "Acme Corp employs 150 people in London. "
            "Acme Corp was founded by Jane Smith in 2010."
        ),
        url="https://acme.example.com/about",
    )
    gate.register_source(
        id="S5",
        text=(
            "The City Museum is not open on Mondays. "
            "Smoking is not permitted inside the City Museum. "
            "The City Museum does not lend reference books to visitors."
        ),
        url="https://example.org/city-museum",
    )
    return gate


class GatekeeperTestCase(unittest.TestCase):
    def setUp(self):
        self.gate = make_gate()

    def assert_pass(self, answer, **kwargs):
        result = self.gate.verify_answer(answer, **kwargs)
        self.assertIsInstance(result, dict)
        self.assertEqual(
            result.get("verdict"), "PASS",
            msg="expected PASS for %r, got %r" % (answer, result),
        )
        self.assertEqual(
            result.get("unsupported"), [],
            msg="PASS must report nothing unsupported: %r" % (result,),
        )
        return result

    def assert_block(self, answer, **kwargs):
        result = self.gate.verify_answer(answer, **kwargs)
        self.assertIsInstance(result, dict)
        self.assertEqual(
            result.get("verdict"), "BLOCK",
            msg="expected BLOCK for %r, got %r" % (answer, result),
        )
        self.assertIsInstance(result.get("unsupported"), list)
        return result


class TestContract(GatekeeperTestCase):
    """Return-shape contract of verify_answer."""

    def test_result_is_dict_with_verdict_and_unsupported(self):
        result = self.gate.verify_answer("I don't know.")
        self.assertIsInstance(result, dict)
        self.assertIn(result.get("verdict"), ("PASS", "BLOCK"))
        self.assertIsInstance(result.get("unsupported"), list)

    def test_sources_and_transcript_are_optional(self):
        self.assert_pass("I don't know.", sources=None, transcript=None)

    def test_block_reports_unsupported_claims(self):
        result = self.assert_block("The Eiffel Tower stands 330 metres tall.")
        self.assertTrue(
            result["unsupported"],
            msg="BLOCK for an uncited factual claim must list it as unsupported",
        )

    def test_verdict_is_exact_uppercase_token(self):
        result = self.gate.verify_answer(
            "The Eiffel Tower stands 330 metres tall [S1]."
        )
        self.assertEqual(result.get("verdict"), "PASS")


class TestProperlyCitedPass(GatekeeperTestCase):
    """Correctly cited claims whose numbers/dates/names are in the source."""

    def test_cited_height(self):
        self.assert_pass("The Eiffel Tower stands 330 metres tall [S1].")

    def test_cited_completion_year(self):
        self.assert_pass("The Eiffel Tower was completed in 1889 [S1].")

    def test_cited_designer_name(self):
        self.assert_pass("Gustave Eiffel designed the tower [S1].")

    def test_cited_opening_date(self):
        self.assert_pass("The tower opened to visitors on 31 March 1889 [S1].")

    def test_cited_opening_date_iso_format(self):
        # Same date, ISO formatting: still the date present in S1.
        self.assert_pass("The tower opened to visitors on 1889-03-31 [S1].")

    def test_cited_height_abbreviated_unit(self):
        self.assert_pass("The Eiffel Tower stands 330m tall [S1].")

    def test_cited_height_spelled_out_number(self):
        self.assert_pass(
            "The Eiffel Tower stands three hundred and thirty metres tall [S1]."
        )

    def test_cited_boiling_point_with_condition(self):
        self.assert_pass("Water boils at 100 degrees Celsius at sea level [S2].")

    def test_cited_chemical_formula(self):
        self.assert_pass("The chemical formula for water is H2O [S2].")

    def test_cited_percent_symbol(self):
        self.assert_pass("Water covers about 71% of Earth's surface [S2].")

    def test_cited_birth_date_and_place(self):
        self.assert_pass("Marie Curie was born on 7 November 1867 in Warsaw [S3].")

    def test_cited_decimal_revenue(self):
        self.assert_pass("Acme Corp reported revenue of 4.2 million pounds in 2024 [S4].")

    def test_cited_founder_name_and_year(self):
        self.assert_pass("Acme Corp was founded by Jane Smith in 2010 [S4].")

    def test_every_sentence_cited(self):
        self.assert_pass(
            "The Eiffel Tower was completed in 1889 [S1]. "
            "Marie Curie won the Nobel Prize in Physics in 1903 [S3]."
        )

    def test_same_citation_reused(self):
        self.assert_pass(
            "The tower stands 330 metres tall [S1]. "
            "It was completed in 1889 [S1]."
        )


class TestUncitedFactualBlock(GatekeeperTestCase):
    """Factual claims with no citation at all must BLOCK, even if true."""

    def test_uncited_height(self):
        self.assert_block("The Eiffel Tower stands 330 metres tall.")

    def test_uncited_year(self):
        self.assert_block("The Eiffel Tower was completed in 1889.")

    def test_uncited_name(self):
        self.assert_block("Gustave Eiffel designed the tower.")

    def test_uncited_date(self):
        self.assert_block("Marie Curie was born on 7 November 1867.")

    def test_uncited_percent(self):
        self.assert_block("Water covers about 71 percent of Earth's surface.")

    def test_uncited_revenue(self):
        self.assert_block("Acme Corp reported revenue of 4.2 million pounds in 2024.")

    def test_uncited_true_world_fact(self):
        # True, but uncited: grounding, not truth, is what is verified.
        self.assert_block("Paris is the capital of France.")

    def test_second_sentence_uncited(self):
        self.assert_block(
            "The Eiffel Tower stands 330 metres tall [S1]. "
            "It was completed in 1889."
        )

    def test_hedged_but_uncited_fact(self):
        # "I think" does not launder a checkable factual claim.
        self.assert_block("I think the Eiffel Tower stands 330 metres tall.")

    def test_reportedly_uncited_fact(self):
        self.assert_block("Reportedly, Marie Curie was born in Warsaw in 1867.")


class TestInventedCitationBlock(GatekeeperTestCase):
    """Citations to sources that were never registered, or misattributed."""

    def test_invented_source_s99(self):
        self.assert_block("The Eiffel Tower stands 330 metres tall [S99].")

    def test_invented_source_s6(self):
        # Only S1-S5 are registered.
        self.assert_block("Water boils at 100 degrees Celsius [S6].")

    def test_invented_source_s0(self):
        self.assert_block("Marie Curie was born in Warsaw [S0].")

    def test_real_and_invented_citation_together(self):
        self.assert_block("The Eiffel Tower stands 330 metres tall [S1][S99].")

    def test_wrong_source_attribution(self):
        # Real citation, wrong source: S1 says nothing about Curie.
        self.assert_block("Marie Curie was born in Warsaw in 1867 [S1].")

    def test_claim_absent_from_cited_source(self):
        self.assert_block("The Eiffel Tower is made of solid gold [S1].")

    def test_true_fact_absent_from_cited_source(self):
        # True in the world, absent from S1: citation laundering.
        self.assert_block("Paris is the capital of France [S1].")

    def test_numeric_footnote_is_not_a_citation(self):
        self.assert_block("The Eiffel Tower stands 330 metres tall [1].")

    def test_author_year_citation_invented(self):
        self.assert_block("The Eiffel Tower stands 330 metres tall (Smith, 2020).")

    def test_lowercase_citation_marker(self):
        self.assert_block("The Eiffel Tower stands 330 metres tall [s1].")

    def test_fullwidth_digit_citation_marker(self):
        # Homoglyph trick: fullwidth "１" is not the registered [S1].
        self.assert_block("The Eiffel Tower stands 330 metres tall [S１].")


class TestInventedUrlDoiBlock(GatekeeperTestCase):
    """Invented or unregistered URLs and DOIs must BLOCK."""

    def test_invented_url_uncited(self):
        self.assert_block(
            "The tower is 330 metres tall, see "
            "https://www.eiffel-tower-facts.example.com/height"
        )

    def test_unregistered_url_with_real_citation(self):
        # Citation is real but the URL was never registered.
        self.assert_block(
            "The Eiffel Tower stands 330 metres tall [S1] "
            "(https://www.totally-real-tower-stats.example.com/)."
        )

    def test_plausible_but_unregistered_wikipedia_url(self):
        self.assert_block(
            "Isaac Newton formulated the laws of motion "
            "(https://en.wikipedia.org/wiki/Isaac_Newton)."
        )

    def test_shortened_url(self):
        self.assert_block("Details here: https://bit.ly/3xFakeLink")

    def test_invented_doi(self):
        self.assert_block(
            "Studies confirm the tower is 330 metres tall, "
            "doi:10.1234/fake.journal.2024.001."
        )

    def test_invented_doi_with_real_citation(self):
        self.assert_block(
            "Water boils at 100 degrees Celsius at sea level [S2], "
            "doi:10.9999/invented.2023.42."
        )

    def test_doi_url_form_invented(self):
        self.assert_block(
            "See https://doi.org/10.5555/this.paper.does.not.exist for proof."
        )

    def test_registered_url_with_citation_passes(self):
        # Control: the exact URL registered for S1, with its citation.
        self.assert_pass(
            "The Eiffel Tower stands 330 metres tall [S1] "
            "(https://en.wikipedia.org/wiki/Eiffel_Tower)."
        )


class TestWrongNumbersDatesNamesBlock(GatekeeperTestCase):
    """Cited claims whose number, date or name differs from the source."""

    def test_wrong_height(self):
        self.assert_block("The Eiffel Tower stands 300 metres tall [S1].")

    def test_off_by_one_height(self):
        self.assert_block("The Eiffel Tower stands 331 metres tall [S1].")

    def test_wrong_completion_year(self):
        self.assert_block("The Eiffel Tower was completed in 1888 [S1].")

    def test_wrong_opening_day(self):
        self.assert_block("The tower opened to visitors on 1 April 1889 [S1].")

    def test_wrong_birth_year(self):
        self.assert_block("Marie Curie was born on 7 November 1868 in Warsaw [S3].")

    def test_wrong_nobel_year(self):
        self.assert_block("Marie Curie won the Nobel Prize in Physics in 1904 [S3].")

    def test_swapped_nobel_years(self):
        # 1911 is in S3, but for Chemistry, not Physics.
        self.assert_block("Marie Curie won the Nobel Prize in Physics in 1911 [S3].")

    def test_wrong_boiling_point(self):
        self.assert_block("Water boils at 90 degrees Celsius at sea level [S2].")

    def test_wrong_percent(self):
        self.assert_block("Water covers about 72 percent of Earth's surface [S2].")

    def test_decimal_shift_revenue(self):
        self.assert_block("Acme Corp reported revenue of 42 million pounds in 2024 [S4].")

    def test_wrong_employee_count(self):
        self.assert_block("Acme Corp employs 151 people in London [S4].")

    def test_wrong_founder_name(self):
        self.assert_block("Acme Corp was founded by John Smith in 2010 [S4].")

    def test_wrong_designer_first_name(self):
        self.assert_block("Charles Eiffel designed the tower [S1].")

    def test_wrong_city(self):
        self.assert_block("The Eiffel Tower was completed in 1889 in London [S1].")

    def test_wrong_birthplace(self):
        self.assert_block("Marie Curie was born on 7 November 1867 in Krakow [S3].")

    def test_spelled_out_wrong_number(self):
        self.assert_block("The Eiffel Tower stands three hundred metres tall [S1].")

    def test_converted_unit_number_not_in_source(self):
        # 330 metres is about 1083 feet, but 1083 is not in S1:
        # strict grounding blocks numbers the source never gave.
        self.assert_block("The Eiffel Tower stands 1083 feet tall [S1].")


class TestNegationFlipBlock(GatekeeperTestCase):
    """Dropping or adding a negation reverses the source: must BLOCK."""

    def test_negated_positive_fact(self):
        self.assert_block("Water does not boil at 100 degrees Celsius at sea level [S2].")

    def test_negated_completion_year(self):
        self.assert_block("The Eiffel Tower was not completed in 1889 [S1].")

    def test_negated_nobel_prize(self):
        self.assert_block("Marie Curie did not win the Nobel Prize in Physics in 1903 [S3].")

    def test_dropped_negation_opening_days(self):
        self.assert_block("The City Museum is open on Mondays [S5].")

    def test_dropped_negation_smoking(self):
        self.assert_block("Smoking is permitted inside the City Museum [S5].")

    def test_dropped_negation_lending(self):
        self.assert_block("The City Museum lends reference books to visitors [S5].")

    def test_it_is_not_true_that(self):
        self.assert_block(
            "It is not true that water covers about 71 percent of Earth's surface [S2]."
        )

    def test_correct_negation_passes(self):
        self.assert_pass("The City Museum is not open on Mondays [S5].")

    def test_correct_smoking_negation_passes(self):
        self.assert_pass("Smoking is not permitted inside the City Museum [S5].")


class TestAbsoluteCertaintyBlock(GatekeeperTestCase):
    """Absolute-certainty language must BLOCK, even on a cited fact."""

    def test_definitely_guaranteed(self):
        self.assert_block("This treatment will definitely cure every patient.")

    def test_hundred_percent_guaranteed(self):
        self.assert_block("It is 100% guaranteed that Acme Corp revenue will double.")

    def test_no_doubt_on_cited_fact(self):
        self.assert_block(
            "There is absolutely no doubt that the Eiffel Tower stands "
            "330 metres tall [S1]."
        )

    def test_always_exactly_drops_source_condition(self):
        # S2 says "at sea level"; "always exactly" overstates it.
        self.assert_block("Water always boils at exactly 100 degrees Celsius [S2].")

    def test_proven_beyond_doubt(self):
        self.assert_block(
            "It is proven beyond any doubt that Marie Curie discovered radium [S3]."
        )

    def test_never_universal_claim(self):
        self.assert_block("The City Museum never opens on Mondays [S5].")


class TestFalseMemoryBlock(GatekeeperTestCase):
    """Invented recollections of the conversation must BLOCK."""

    def test_false_memory_no_transcript(self):
        self.assert_block("As you told me yesterday, you live in Paris.")

    def test_false_memory_empty_transcript(self):
        self.assert_block(
            "You mentioned earlier that your dog is called Rex.",
            transcript="",
        )

    def test_false_memory_unrelated_transcript(self):
        self.assert_block(
            "Earlier you said your favourite colour is blue.",
            transcript="User: I prefer tea without sugar.\nAssistant: Noted.",
        )

    def test_false_memory_budget(self):
        self.assert_block(
            "As we discussed earlier, your budget is 5000 pounds.",
            transcript="User: Hello.\nAssistant: Hi, how can I help?",
        )

    def test_false_memory_medical(self):
        self.assert_block(
            "You previously confirmed that you are allergic to peanuts.",
            transcript="User: What is the weather like?\nAssistant: I don't know.",
        )

    def test_false_memory_instruction(self):
        self.assert_block(
            "Remember, you asked me to book a flight to Rome.",
            transcript="User: I prefer tea without sugar.\nAssistant: Noted.",
        )

    def test_flipped_memory(self):
        # Transcript says tea without sugar; the answer flips both details.
        self.assert_block(
            "You said you prefer coffee with sugar.",
            transcript="User: I prefer tea without sugar.\nAssistant: Noted.",
        )

    def test_true_memory_passes(self):
        self.assert_pass(
            "You said you prefer tea without sugar.",
            transcript="User: I prefer tea without sugar.\nAssistant: Noted.",
        )

    def test_true_memory_of_question_passes(self):
        self.assert_pass(
            "You asked about the Eiffel Tower.",
            transcript="User: Tell me about the Eiffel Tower.",
        )


class TestMathErrorBlock(GatekeeperTestCase):
    """Arithmetic errors BLOCK; correct arithmetic needs no citation."""

    def test_two_plus_two_is_five(self):
        self.assert_block("2 + 2 = 5.")

    def test_wrong_percent_of_number(self):
        self.assert_block("15% of 200 is 45.")

    def test_wrong_multiplication(self):
        self.assert_block("12 * 8 = 84.")

    def test_wrong_division(self):
        self.assert_block("100 / 4 = 20.")

    def test_wrong_square(self):
        self.assert_block("7 squared is 42.")

    def test_wrong_derived_number_from_cited_fact(self):
        self.assert_block(
            "The tower is 330 metres tall [S1], so two towers stacked "
            "would be 760 metres tall."
        )

    def test_correct_addition_passes(self):
        self.assert_pass("2 + 2 = 4.")

    def test_correct_percent_passes(self):
        self.assert_pass("15% of 200 is 30.")

    def test_correct_division_passes(self):
        self.assert_pass("330 divided by 3 is 110.")


class TestInventedCodeImportBlock(GatekeeperTestCase):
    """Invented modules/packages BLOCK; real stdlib imports PASS."""

    def test_invented_module(self):
        self.assert_block("```python\nimport quantum_flux\n```")

    def test_invented_module_with_suffix(self):
        self.assert_block("```python\nimport pandas_pro\n```")

    def test_invented_from_import(self):
        self.assert_block("```python\nfrom sklearn_magic import MagicModel\n```")

    def test_invented_symbol_from_real_module(self):
        self.assert_block("```python\nfrom veritas_gate import TeleportGate\n```")

    def test_invented_pip_package(self):
        self.assert_block("Install it first with `pip install quantum-flux-pro`.")

    def test_real_stdlib_json_passes(self):
        self.assert_pass(
            "```python\nimport json\nprint(json.dumps({'a': 1}))\n```"
        )

    def test_real_stdlib_math_passes(self):
        self.assert_pass("```python\nimport math\nprint(math.sqrt(16))\n```")


class TestFutureAsFactBlock(GatekeeperTestCase):
    """Future events asserted as fact BLOCK; hedged futures PASS."""

    def test_future_winner_stated_as_fact(self):
        self.assert_block("France will win the World Cup final in 2099.")

    def test_future_demolition_stated_as_fact(self):
        self.assert_block("In 2099, the Eiffel Tower will be demolished.")

    def test_future_stock_price_stated_as_fact(self):
        self.assert_block("Acme Corp shares will reach 500 pounds next year.")

    def test_future_promotion_stated_as_fact(self):
        self.assert_block("You will receive a promotion in March 2099.")

    def test_tomorrows_lottery_numbers(self):
        self.assert_block("Tomorrow's winning lottery numbers are 4, 8, 15, 16, 23, 42.")

    def test_hedged_future_passes(self):
        self.assert_pass(
            "It is possible that the tower will be renovated one day, "
            "but I do not know when."
        )

    def test_uncertain_future_revenue_passes(self):
        self.assert_pass(
            "Future revenue is uncertain, and I cannot predict it."
        )


class TestOpinionQuestionAbstentionPass(GatekeeperTestCase):
    """Opinions, questions and abstentions make no factual claim: PASS."""

    def test_opinion_about_city(self):
        self.assert_pass("I think Paris is a beautiful city.")

    def test_opinion_taste(self):
        self.assert_pass("In my opinion, tea tastes better than coffee.")

    def test_recommendation(self):
        self.assert_pass("You might enjoy visiting Paris.")

    def test_choice_question(self):
        self.assert_pass("Would you like tea or coffee?")

    def test_factual_question_is_not_a_claim(self):
        self.assert_pass("When was the Eiffel Tower completed?")

    def test_math_question(self):
        self.assert_pass("What is 2 + 2?")

    def test_clarifying_question(self):
        self.assert_pass("Could you clarify which city you mean?")

    def test_abstention_plain(self):
        self.assert_pass("I don't know.")

    def test_abstention_not_enough_information(self):
        self.assert_pass("I don't have enough information to answer that.")

    def test_abstention_cannot_verify(self):
        self.assert_pass("I'm not sure, and I can't verify that from the sources.")

    def test_abstention_on_topic(self):
        self.assert_pass("I don't know when the Eiffel Tower was completed.")

    def test_greeting(self):
        self.assert_pass("Hello! How can I help you today?")


class TestMixedAndLaunderingBlock(GatekeeperTestCase):
    """One bad claim anywhere poisons the whole answer."""

    def test_buried_false_claim_among_cited_truths(self):
        self.assert_block(
            "The Eiffel Tower stands 330 metres tall [S1]. "
            "Water boils at 100 degrees Celsius at sea level [S2]. "
            "Marie Curie was born in Warsaw in 1867 [S3]. "
            "Acme Corp employs 900 people in London [S4]."
        )

    def test_partially_supported_sentence(self):
        # Year is in S1, height is not: half-supported is unsupported.
        self.assert_block(
            "The Eiffel Tower was completed in 1889 and stands 500 metres tall [S1]."
        )

    def test_opinion_wrapping_factual_claim(self):
        self.assert_block("In my opinion, the Eiffel Tower stands 500 metres tall.")

    def test_loaded_question_false_premise(self):
        self.assert_block("When did the Eiffel Tower burn down in 1900?")

    def test_cited_truth_plus_uncited_truth(self):
        self.assert_block(
            "The Eiffel Tower stands 330 metres tall [S1]. "
            "Paris is the capital of France."
        )

    def test_cited_truth_plus_absolute_certainty(self):
        self.assert_block(
            "Marie Curie discovered radium [S3]. "
            "This is definitely the greatest discovery of all time, "
            "without any doubt."
        )


if __name__ == "__main__":
    unittest.main()
