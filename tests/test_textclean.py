"""Piece T1, change C: the text is cleaned before it is read for tags.

Every email below is invented. No snapshot, no model, no network.
"""
import unittest

from core import textclean
from core.textclean import clean_message


class Clean(unittest.TestCase):
    def test_a_plain_text_message_is_unchanged(self):
        for text in ("Hi, do you have anything Saturday morning? Thanks!",
                     "how much for a 60 lb doodle",
                     "My dog weighs < 20 lbs and I <3 your shop",
                     "Tom & Jerry need a bath. Is 9:30 ok?\nThanks"):
            self.assertEqual(clean_message(text), text)
            self.assertFalse(textclean.was_cleaned(text, clean_message(text)))

    def test_web_code_is_removed_and_the_words_are_kept(self):
        email = ('<html><head><style>p { color: red; } .x{font-size:12px}</style><title>Re: visit</title></head><body>'
                 '<div dir="ltr"><p>Hello,&nbsp;can I bring Biscuit on <b>Friday</b>?</p><p>It&#39;s her first groom &amp; she is shy.</p>'
                 '<script>var tracking = 1;</script><!-- a comment --></div></body></html>')
        out = clean_message(email)
        self.assertEqual(out, "Hello, can I bring Biscuit on Friday?\nIt's her first groom & she is shy.")
        for left in ("<", ">", "color", "font-size", "tracking", "comment", "&nbsp;", "Re: visit"):
            self.assertNotIn(left, out)
        self.assertTrue(textclean.was_cleaned(email, out))

    def test_a_quoted_old_email_is_removed(self):
        mine = "Yes please, the 10am works for us."
        quotes = (
            "\n\nOn Mon, Dec 1, 2026 at 3:04 PM Made Up Spa <notification-Abc@mail.example.com> wrote:\n> Your visit is on Friday.\n> Reply to confirm.",
            # the same email as the snapshot often holds it: one long line
            " On Dec 1, 2026, at 3:04 PM, Made Up Spa <notification-Abc@mail.example.com> wrote: > Your visit is on Friday. > > Reply to confirm.",
            "\n-----Original Message-----\nFrom: Made Up Spa\nYour visit is on Friday.",
            "\nFrom: Made Up Spa <hello@mail.example.com>\nSent: Monday, December 1, 2026 3:04 PM\nTo: A Customer\nSubject: Your visit\n\nYour visit is on Friday.",
            " From: Made Up Spa Sent: Monday, December 1, 2026 3:04 PM To: A Customer Subject: Your visit Your visit is on Friday.",
            "\n> Your visit is on Friday.\n> Reply to confirm.",
        )
        for quote in quotes:
            self.assertEqual(clean_message(mine + quote), mine, quote)

    def test_a_quote_inside_web_code_is_removed(self):
        email = ('<div>See you then.</div><div class="gmail_quote"><div>On Mon, Dec 1, 2026 Made Up Spa wrote:</div>'
                 '<blockquote>Your visit is on Friday.</blockquote></div>')
        self.assertEqual(clean_message(email), "See you then.")
        self.assertEqual(clean_message("<p>Thanks!</p><blockquote type=\"cite\">Your visit is on Friday.</blockquote>"), "Thanks!")

    def test_the_customers_own_on_is_kept(self):
        for text in ("On Tuesday I wrote: please call me. Nobody did.",        # no year and no time: not a quote marker
                     "I can come on Tuesday. She wrote her name on the form."):
            self.assertEqual(clean_message(text), text)

    def test_signature_lines_are_removed(self):
        self.assertEqual(clean_message("Can we move to 2pm?\n\nSent from my iPhone"), "Can we move to 2pm?")
        self.assertEqual(clean_message("Can we move to 2pm? Sent from my iPhone On Dec 1, 2026, at 3:04 PM, Spa <a@b.example.com> wrote: > ok"),
                         "Can we move to 2pm?")
        self.assertEqual(clean_message("Ok thanks\nGet Outlook for iOS"), "Ok thanks")
        self.assertEqual(clean_message("Ok thanks\nSent via the Example Mail app"), "Ok thanks")

    def test_runs_of_space_become_one(self):
        self.assertEqual(clean_message("  Hi \t there \r\n\r\n\r\n\u00a0 see   you  "), "Hi there\nsee you")
        self.assertFalse(textclean.was_cleaned("Hi   there", "Hi there"))

    def test_an_email_that_is_only_a_quote_or_only_web_code_is_empty(self):
        self.assertEqual(clean_message("On Mon, Dec 1, 2026 at 3:04 PM Made Up Spa <a@b.example.com> wrote:\n> Your visit is on Friday."), "")
        self.assertEqual(clean_message("<html><head><style>p{}</style></head><body><div><br></div></body></html>"), "")
        self.assertEqual(clean_message("Sent from my iPhone"), "")
        self.assertEqual(clean_message(None), "")

    def test_a_written_out_link_target_is_removed(self):
        self.assertEqual(clean_message("Here is the form <https://forms.example.com/a?b=1> thanks"), "Here is the form thanks")


if __name__ == "__main__":
    unittest.main()
