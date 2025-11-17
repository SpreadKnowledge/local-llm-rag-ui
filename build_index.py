from pathlib import Path
import os

from pypdf import PdfReader
from pptx import Presentation
from docx import Document as DocxDocument
from openpyxl import load_workbook

from langchain_ollama import OllamaEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.documents import Document as LCDocument  # ← ここが重要！

# ===== 設定 =====
DATA_DIR = Path("data")            # RAG 対象ファイルを入れるフォルダ
INDEX_DIR = Path("vector_store")   # ここに FAISS インデックスが保存される
EMBED_MODEL_NAME = "nomic-embed-text"   # Ollama の埋め込みモデル名


# ===== 各ファイルタイプのテキスト抽出 =====

def load_text_file(path: Path) -> str:
    with path.open("r", encoding="utf-8", errors="ignore") as f:
        return f.read()


def load_pdf(path: Path) -> str:
    texts = []
    reader = PdfReader(str(path))
    for page in reader.pages:
        try:
            t = page.extract_text() or ""
        except Exception:
            t = ""
        if t.strip():
            texts.append(t)
    return "\n".join(texts)


def load_pptx(path: Path) -> str:
    prs = Presentation(str(path))
    texts = []
    for slide in prs.slides:
        for shape in slide.shapes:
            if hasattr(shape, "text"):
                t = shape.text
                if t and t.strip():
                    texts.append(t)
    return "\n".join(texts)


def load_docx(path: Path) -> str:
    doc = DocxDocument(str(path))
    texts = []
    for para in doc.paragraphs:
        t = para.text
        if t and t.strip():
            texts.append(t)
    return "\n".join(texts)


def load_xlsx(path: Path) -> str:
    wb = load_workbook(str(path), data_only=True)
    texts = []
    for sheet in wb.worksheets:
        for row in sheet.iter_rows(values_only=True):
            for cell in row:
                if isinstance(cell, str) and cell.strip():
                    texts.append(cell)
    return "\n".join(texts)


def load_any(path: Path) -> str:
    ext = path.suffix.lower()

    try:
        if ext in [".txt", ".md"]:
            return load_text_file(path)
        elif ext == ".pdf":
            return load_pdf(path)
        elif ext == ".pptx":
            return load_pptx(path)
        elif ext == ".docx":
            return load_docx(path)
        elif ext in [".xlsx", ".xlsm"]:
            return load_xlsx(path)
        else:
            return ""
    except Exception as e:
        print(f"[WARN] {path}: 読み込み失敗: {e}")
        return ""


def iter_target_files(base_dir: Path):
    target_exts = {
        ".txt", ".md",
        ".pdf",
        ".pptx",
        ".docx",
        ".xlsx", ".xlsm",
    }
    for root, _, files in os.walk(base_dir):
        for fname in files:
            ext = Path(fname).suffix.lower()
            if ext in target_exts:
                yield Path(root) / fname


def main():
    if not DATA_DIR.exists():
        print(f"{DATA_DIR} がありません。")
        return

    all_docs = []

    # ファイル一括処理
    for path in iter_target_files(DATA_DIR):
        text = load_any(path)
        if not text.strip():
            print(f"{path}: テキスト抽出できずスキップ")
            continue

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=800,
            chunk_overlap=200,
            separators=["\n\n", "\n", "。", " "],
        )
        chunks = splitter.split_text(text)

        print(f"{path} -> {len(chunks)} chunks")

        for chunk in chunks:
            doc = LCDocument(
                page_content=chunk,
                metadata={"source": str(path)},
            )
            all_docs.append(doc)

    if not all_docs:
        print("インデックス対象が空です。data/ にファイルを置いてください。")
        return

    print("埋め込み生成 → FAISS インデックス作成中（Ollama が起動している必要あり）...")
    embeddings = OllamaEmbeddings(model=EMBED_MODEL_NAME)
    vs = FAISS.from_documents(all_docs, embeddings)

    INDEX_DIR.mkdir(exist_ok=True)
    vs.save_local(str(INDEX_DIR))

    print(f"✅ インデックス作成完了: {INDEX_DIR} に保存")


if __name__ == "__main__":
    main()
