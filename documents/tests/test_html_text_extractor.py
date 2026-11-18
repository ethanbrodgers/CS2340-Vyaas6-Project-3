from django.test import SimpleTestCase

from documents.services.html_text_extractor import HtmlTextExtractor
from documents.tests.ingestion_support import ARTICLE_HTML


class HtmlTextExtractorTests(SimpleTestCase):
    def test_keeps_title_and_main_text_without_menus_scripts_or_footer(self):
        page = HtmlTextExtractor().extract(ARTICLE_HTML)

        self.assertEqual(page.title, "Disaster Housing Help")
        self.assertEqual(
            page.text,
            "Temporary housing\n\n"
            "FEMA can pay for a hotel while your home is repaired.\n\n"
            "Apply within 60 days of the disaster declaration.",
        )

    def test_page_without_main_element_keeps_body_text_but_drops_frame(self):
        html = (
            "<body><nav>Menu</nav><header>Site name</header><div>First point.</div>"
            "<p>Second <b>bold</b> point.</p><footer>Links</footer></body>"
        )

        page = HtmlTextExtractor().extract(html)

        self.assertEqual(page.text, "First point.\n\nSecond bold point.")

    def test_header_inside_article_is_kept(self):
        html = "<article><header><h1>Appeals</h1></header><p>You can appeal.</p></article>"

        self.assertEqual(HtmlTextExtractor().extract(html).text, "Appeals\n\nYou can appeal.")

    def test_hidden_and_navigation_role_elements_are_dropped(self):
        html = (
            '<main><div role="navigation">Skip links</div><p hidden>Hidden</p>'
            '<p aria-hidden="true">Icon text</p><p>Visible.</p></main>'
        )

        self.assertEqual(HtmlTextExtractor().extract(html).text, "Visible.")

    def test_entities_and_whitespace_are_cleaned(self):
        html = "<p>Food  &amp;\n   water&nbsp;now</p>"

        self.assertEqual(HtmlTextExtractor().extract(html).text, "Food & water now")

    def test_unclosed_tags_do_not_hide_following_text(self):
        html = "<main><p>One<p>Two<ul><li>Three<li>Four</ul></main>"

        self.assertEqual(HtmlTextExtractor().extract(html).text, "One\n\nTwo\n\nThree\n\nFour")

    def test_svg_title_is_not_used_as_page_title(self):
        html = "<body><svg><title>Logo</title></svg><p>Text.</p></body>"

        page = HtmlTextExtractor().extract(html)

        self.assertEqual(page.title, "")
        self.assertEqual(page.text, "Text.")

    def test_page_with_only_scripts_has_no_text(self):
        html = "<html><head><title>App</title></head><body><script>render()</script></body></html>"

        self.assertEqual(HtmlTextExtractor().extract(html).text, "")
