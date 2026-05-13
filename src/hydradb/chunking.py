import re


class TextChunker:
    def __init__(self, size: int = 900, overlap: int = 120) -> None:
        if size < 1 or overlap < 0 or overlap >= size:
            raise ValueError("chunk size must be positive and overlap smaller than size")
        self.size = size
        self.overlap = overlap

    def split(self, text: str) -> list[str]:
        normalized = re.sub(r"\r\n?", "\n", text).strip()
        if not normalized:
            return []

        chunks: list[str] = []
        start = 0
        while start < len(normalized):
            hard_end = min(start + self.size, len(normalized))
            end = hard_end
            if hard_end < len(normalized):
                boundary = max(
                    normalized.rfind("\n", start, hard_end),
                    normalized.rfind(". ", start, hard_end),
                    normalized.rfind(" ", start, hard_end),
                )
                if boundary > start + self.size // 2:
                    end = boundary + 1
            chunk = normalized[start:end].strip()
            if chunk:
                chunks.append(chunk)
            if end >= len(normalized):
                break
            start = max(start + 1, end - self.overlap)
        return chunks
