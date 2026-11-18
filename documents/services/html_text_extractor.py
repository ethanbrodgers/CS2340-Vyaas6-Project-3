# Turns a web page's HTML into its title and readable text, using Python's built-in HTML parser.
from dataclasses import dataclass
from html.parser import HTMLParser


@dataclass(frozen=True)
class ExtractedPage:
    """The readable parts of a web page."""

    title: str
    text: str


class HtmlTextExtractor:
    """Keep a page's title and main text; drop scripts, styles, menus, headers, footers, and forms."""

    def extract(self, html):
        """Return the page title and its text, with a blank line between paragraphs."""
        collector = _TextCollector()
        collector.feed(html)
        collector.close()
        return ExtractedPage(title=collector.title(), text=collector.text())


class _TextCollector(HTMLParser):
    """Collect text block by block while tracking which elements are open."""

    SKIPPED_TAGS = {
        "script", "style", "noscript", "template", "svg", "canvas", "object", "iframe",
        "head", "nav", "aside", "form", "button", "select", "textarea", "dialog",
    }
    # Page headers and footers hold site menus and links, except inside an article.
    FRAME_TAGS = {"header", "footer"}
    SKIPPED_ROLES = {"navigation", "banner", "contentinfo", "search", "complementary", "dialog"}
    CONTENT_TAGS = {"main", "article"}
    BLOCK_TAGS = {
        "p", "div", "section", "main", "article", "header", "footer", "li", "ul", "ol", "dl",
        "dt", "dd", "h1", "h2", "h3", "h4", "h5", "h6", "table", "tr", "blockquote", "pre",
        "figure", "figcaption", "address", "details", "summary", "body",
    }
    LINE_BREAK_TAGS = {"br", "hr"}
    CELL_TAGS = {"td", "th"}
    VOID_TAGS = {
        "area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
        "param", "source", "track", "wbr",
    }

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.__open = []
        self.__line = []
        self.__all_blocks = []
        self.__content_blocks = []
        self.__title_parts = []
        self.__in_title = False
        self.__title_done = False

    def title(self):
        """Return the text of the page's <title>, with whitespace tidied."""
        return " ".join("".join(self.__title_parts).split())

    def text(self):
        """Return the main content's paragraphs if the page marks them, else every paragraph."""
        self.__end_block()
        blocks = self.__content_blocks or self.__all_blocks
        return "\n\n".join(blocks)

    def handle_starttag(self, tag, attrs):
        """Track the element and start a new paragraph where the element begins one."""
        if tag == "title" and not self.__title_done and not self.__inside("svg"):
            self.__in_title = True
        if tag in self.BLOCK_TAGS or tag in self.LINE_BREAK_TAGS:
            self.__end_block()
        elif tag in self.CELL_TAGS:
            self.__line.append(" ")
        if tag not in self.VOID_TAGS:
            self.__open.append(self.__element(tag, dict(attrs)))

    def handle_endtag(self, tag):
        """Close the element (and any unclosed elements inside it)."""
        if tag == "title" and self.__in_title:
            self.__in_title = False
            self.__title_done = True
        if tag in self.BLOCK_TAGS:
            self.__end_block()
        self.__close(tag)

    def handle_data(self, data):
        """Keep text that is outside skipped elements."""
        if self.__in_title:
            self.__title_parts.append(data)
        elif not self.__is_skipping():
            self.__line.append(data)

    def __element(self, tag, attrs):
        role = (attrs.get("role") or "").lower()
        is_content = tag in self.CONTENT_TAGS or role == "main"
        return (tag, self.__should_skip(tag, attrs, role), is_content)

    def __should_skip(self, tag, attrs, role):
        if tag in self.SKIPPED_TAGS or role in self.SKIPPED_ROLES:
            return True
        if "hidden" in attrs or (attrs.get("aria-hidden") or "").lower() == "true":
            return True
        return tag in self.FRAME_TAGS and not self.__in_content()

    def __close(self, tag):
        tags = [element[0] for element in self.__open]
        if tag in tags:
            last = len(tags) - 1 - tags[::-1].index(tag)
            del self.__open[last:]

    def __inside(self, tag):
        return any(element[0] == tag for element in self.__open)

    def __is_skipping(self):
        return any(element[1] for element in self.__open)

    def __in_content(self):
        return any(element[2] for element in self.__open)

    def __end_block(self):
        block = " ".join("".join(self.__line).split())
        self.__line = []
        if not block:
            return
        self.__all_blocks.append(block)
        if self.__in_content():
            self.__content_blocks.append(block)
