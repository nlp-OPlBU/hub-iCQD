"""Document upload decoding and supported résumé format parsers."""
import base64
import binascii
import io
import re
import zipfile
from pathlib import PurePath
from xml.etree import ElementTree

from models import ParseDocumentRequest, ParseDocumentResponse


class DocumentParser:
    """Extract and normalize text from supported résumé formats."""

    MAX_DOCUMENT_BYTES = 8 * 1024 * 1024
    MAX_TEXT_LENGTH = 60_000
    DOCX_NAMESPACE = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

    def __init__(self, *, max_bytes: int = MAX_DOCUMENT_BYTES, max_text_length: int = MAX_TEXT_LENGTH):
        self.max_bytes = max_bytes
        self.max_text_length = max_text_length
        self._parsers = {
            ".txt": self._parse_plain_text,
            ".md": self._parse_plain_text,
            ".text": self._parse_plain_text,
            ".docx": self._parse_docx,
            ".pdf": self._parse_pdf,
        }

    def parse(self, filename: str, content: bytes) -> str:
        if not isinstance(content, bytes) or not content:
            raise ValueError("文件内容无效")
        if len(content) > self.max_bytes:
            raise ValueError("文件不能超过 8 MB")
        extension = PurePath(filename or "").suffix.lower()
        parser = self._parsers.get(extension)
        if parser is None:
            raise ValueError("支持 TXT、Markdown、DOCX 和 PDF 文件")
        text = parser(content)
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
        if not text:
            raise ValueError("没有从文件中提取到文字，请检查文件内容或直接粘贴文本")
        return text[:self.max_text_length]

    @staticmethod
    def _parse_plain_text(content: bytes) -> str:
        return content.decode("utf-8-sig", errors="replace")

    @classmethod
    def _parse_docx(cls, content: bytes) -> str:
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                xml = archive.read("word/document.xml")
            root = ElementTree.fromstring(xml)
        except (KeyError, zipfile.BadZipFile, ElementTree.ParseError) as exc:
            raise ValueError("无法读取 DOCX 文件") from exc
        paragraphs = []
        for paragraph in root.iter(cls.DOCX_NAMESPACE + "p"):
            words = [node.text or "" for node in paragraph.iter(cls.DOCX_NAMESPACE + "t")]
            line = "".join(words).strip()
            if line:
                paragraphs.append(line)
        return "\n".join(paragraphs)

    @staticmethod
    def _parse_pdf(content: bytes) -> str:
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise ValueError("当前环境未安装 PDF 解析组件；请上传 DOCX/TXT，或将 PDF 内容复制到文本框") from exc
        try:
            reader = PdfReader(io.BytesIO(content))
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        except Exception as exc:
            raise ValueError("无法读取 PDF，请确认文件未加密且包含可复制文字") from exc


DOCUMENT_PARSER = DocumentParser()


def parse_document(request: ParseDocumentRequest) -> ParseDocumentResponse:
    if len(request.content_base64) > 12 * 1024 * 1024:
        raise ValueError("文件不能为空且不能超过 8 MB")
    try:
        content = base64.b64decode(request.content_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("文件内容编码无效") from exc
    if not content or len(content) > 8 * 1024 * 1024:
        raise ValueError("文件不能为空且不能超过 8 MB")
    return ParseDocumentResponse(text=DOCUMENT_PARSER.parse(request.filename, content))
