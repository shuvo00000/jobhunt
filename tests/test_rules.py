import json
import unittest
from pathlib import Path

from evals.run_eval import measure, version_2
from jobhunt_core import rules
from jobhunt_core.config import Settings
from jobhunt_core.text import iso_date, no_long_dashes, strip_html


def hide(title="Graduate Engineer", description="", **settings):
    job = {"title": title, "description": description}
    rules.label_sponsorship(job)
    return rules.reason_to_hide(job, Settings(**settings))


class HidingTests(unittest.TestCase):
    def test_senior_job_is_hidden(self):
        self.assertIn("senior", hide("Senior Python Engineer"))

    def test_words_are_matched_whole(self):
        self.assertEqual(hide("Graduate Salesforce Developer"), "")  # contains "sales"
        self.assertEqual(hide("Graduate Engineer, Leading Fintech"), "")  # contains "lead"
        self.assertEqual(hide(description="You must be scientifically curious."), "")  # "must be sc"

    def test_clearance_is_hidden_unless_it_is_not_needed(self):
        self.assertIn("SC cleared", hide(description="SC cleared candidates only."))
        self.assertEqual(hide(description="No security clearance required."), "")

    def test_years_of_experience(self):
        self.assertIn("5+", hide(description="At least 5 years of experience in Java."))
        self.assertIn("7+", hide(description="You have 7+ years building systems."))
        self.assertIn("6+", hide(description="We have an opening for someone with 6+ years of experience."))
        self.assertEqual(hide(description="1-2 years of experience."), "")
        self.assertEqual(hide(description="At least 5 years of experience.", max_years=5), "")

    def test_company_history_is_not_a_requirement(self):
        self.assertEqual(hide(description="Our founders bring 10+ years of experience."), "")
        self.assertEqual(hide(description="15+ years as a company."), "")

    def test_refusal_only_hides_when_sponsorship_is_needed(self):
        text = "We cannot sponsor visas."
        self.assertIn("no sponsorship", hide(description=text))
        self.assertEqual(hide(description=text, need_sponsorship=False), "")


class SponsorshipTests(unittest.TestCase):
    def test_silence_is_unclear_and_never_an_offer(self):
        self.assertEqual(rules.read_sponsorship("A role in London."), (rules.UNCLEAR, ""))

    def test_the_deciding_sentence_is_returned(self):
        status, sentence = rules.read_sponsorship("Join us. We cannot sponsor visas. Great pension.")
        self.assertEqual((status, sentence), (rules.REFUSES, "We cannot sponsor visas."))

    def test_an_advert_that_says_both_is_left_for_a_person(self):
        self.assertEqual(rules.read_sponsorship("We sponsor visas. We cannot sponsor this role.")[0], rules.DOUBTFUL)

    def test_scores_on_the_labelled_set_do_not_get_worse(self):
        path = Path(__file__).resolve().parents[1] / "evals" / "sponsorship_cases.json"
        score = measure(json.loads(path.read_text(encoding="utf-8")), version_2)
        self.assertGreaterEqual(score["correct"] / score["total"], 0.95)
        self.assertGreaterEqual(score["refusals_caught"] / score["refusals"], 0.95)
        self.assertLessEqual(score["wrongly_hidden"], 1)


class TextTests(unittest.TestCase):
    def test_escaped_html_is_cleaned(self):  # this is how Greenhouse sends it
        self.assertEqual(strip_html("&lt;p&gt;No &lt;strong&gt;sponsorship&lt;/strong&gt;&lt;/p&gt;"), "No sponsorship")

    def test_bullets_stay_on_their_own_lines(self):
        self.assertEqual(strip_html("<ul><li>Pension</li><li>Visa sponsorship</li></ul>"), "Pension\nVisa sponsorship")

    def test_dates(self):
        self.assertEqual(iso_date("24/12/2026"), "2026-12-24")
        self.assertEqual(iso_date("2026-12-24T10:00:00Z"), "2026-12-24")
        self.assertEqual(iso_date(1_766_577_600_000)[:4], "2025")
        self.assertEqual(iso_date(None), "")

    def test_long_dashes_are_replaced(self):
        self.assertEqual(no_long_dashes("Python \u2014 and SQL"), "Python, and SQL")


if __name__ == "__main__":
    unittest.main()
