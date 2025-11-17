import json
from pathlib import Path
from datetime import datetime

import streamlit as st
from langchain_community.vectorstores import FAISS
from langchain_ollama import OllamaEmbeddings, OllamaLLM
from langchain_core.prompts import PromptTemplate

# ====== 設定 ======
INDEX_DIR = Path("vector_store")
CHATS_DIR = Path("chats")
EMBED_MODEL_NAME = "nomic-embed-text"
LLM_MODEL_NAME = "gpt-oss:20b"  # ← 実際に ollama list にあるモデル名に合わせてください


# ====== チャット保存関連 ======

def ensure_chats_dir():
    CHATS_DIR.mkdir(exist_ok=True)


def chat_file_path(chat_id: str) -> Path:
    return CHATS_DIR / f"{chat_id}.json"


def list_chats():
    """保存済みチャットの一覧を新しい順に返す"""
    ensure_chats_dir()
    chats = []
    for p in CHATS_DIR.glob("*.json"):
        try:
            with p.open("r", encoding="utf-8") as f:
                data = json.load(f)
            chats.append(data)
        except Exception:
            continue
    # updated_at の新しい順にソート
    chats.sort(key=lambda c: c.get("updated_at", c.get("created_at", "")), reverse=True)
    return chats


def load_chat(chat_id: str):
    """チャットIDからチャットを読み込む"""
    path = chat_file_path(chat_id)
    if not path.exists():
        return None
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_chat(chat_id: str, title: str, messages: list):
    """チャットを保存"""
    ensure_chats_dir()
    now = datetime.now().isoformat(timespec="seconds")
    data = {
        "id": chat_id,
        "title": title,
        "created_at": st.session_state.get("current_chat_created_at", now),
        "updated_at": now,
        "messages": messages,
    }
    # created_at を初回保存時に固定するため
    st.session_state["current_chat_created_at"] = data["created_at"]

    path = chat_file_path(chat_id)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def create_new_chat():
    """新しいチャットを作成して session_state を初期化"""
    chat_id = datetime.now().strftime("%Y%m%d-%H%M%S")
    title = "新しいチャット"

    st.session_state.current_chat_id = chat_id
    st.session_state.current_chat_title = title
    st.session_state.current_chat_created_at = datetime.now().isoformat(timespec="seconds")
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": "こんにちは！ローカルファイルについて何でも聞いてください 😊",
        }
    ]
    save_chat(chat_id, title, st.session_state.messages)


def delete_chat(chat_id: str):
    """チャットを削除して、別のチャット or 新規チャットに切り替える"""
    path = chat_file_path(chat_id)
    if path.exists():
        path.unlink()  # ファイル削除

    # 残っているチャット一覧を取得
    chats = list_chats()
    if chats:
        # 一番新しいものを開く
        next_chat = chats[0]
        st.session_state.current_chat_id = next_chat["id"]
        st.session_state.current_chat_title = next_chat.get("title", "新しいチャット")
        st.session_state.current_chat_created_at = next_chat.get("created_at")
        st.session_state.messages = next_chat.get("messages", [])
    else:
        # 1件もなくなったら新規チャットを作る
        create_new_chat()


# ====== ベクトルストア ======

@st.cache_resource
def load_vector_store():
    if not INDEX_DIR.exists():
        raise RuntimeError(
            f"ベクトルインデックス {INDEX_DIR} がありません。先に build_index.py を実行してください。"
        )
    embeddings = OllamaEmbeddings(model=EMBED_MODEL_NAME)
    vs = FAISS.load_local(
        str(INDEX_DIR),
        embeddings,
        allow_dangerous_deserialization=True,
    )
    return vs


# ====== RAG 回答生成 ======

def rag_answer(query: str, k: int = 5):
    vs = load_vector_store()
    docs = vs.similarity_search(query, k=k)

    context = "\n\n".join(d.page_content for d in docs)

    system_prompt = """あなたはローカルファイルに基づいて質問に答えるアシスタントです。
以下のコンテキストと質問に基づいて、日本語で丁寧に回答してください。
コンテキストに情報がない場合は「わからない」と答えてください。

特に次のルールを守ってください：
- 箇条書きは Markdown の「-」や「1.」を使って書く
- 表形式の情報は Markdown テーブル記法で書く
  （例）
  | 項目 | 注意点 | 目的 |
  | --- | --- | --- |
  | ～ | ～ | ～ |
- HTMLタグ（<br> など）やタブ文字は使わない

# コンテキスト
{context}

# 質問
{question}
"""

    prompt = PromptTemplate(
        input_variables=["context", "question"],
        template=system_prompt,
    ).format(context=context, question=query)

    llm = OllamaLLM(model=LLM_MODEL_NAME)
    answer = llm.invoke(prompt)

    return answer, docs


# ====== タイトル自動生成 ======

def generate_chat_title_from_messages(messages: list) -> str:
    """チャット内容から短いタイトルを自動生成（失敗時は先頭20文字にフォールバック）"""
    # 一番最初の user メッセージを拾う
    first_user = ""
    for m in messages:
        if m.get("role") == "user":
            first_user = m.get("content", "").strip()
            break

    if not first_user:
        return "新しいチャット"

    # LLM で要約タイトルを生成（失敗したら fallback）
    try:
        llm = OllamaLLM(model=LLM_MODEL_NAME)
        prompt = (
            "次のユーザーの発言内容に対応する、日本語の短いチャットタイトルを1つだけ出力してください。\n"
            "・全角15文字以内\n"
            "・句読点（。、「」、！など）は付けない\n"
            "・余計な説明や前置きは書かず、タイトルだけを書いてください。\n\n"
            f"ユーザーの発言:\n{first_user}\n\n"
            "タイトル:"
        )
        title = llm.invoke(prompt).strip().splitlines()[0]
        if not title:
            raise ValueError("empty title")
        if len(title) > 20:
            title = title[:20] + "…"
        return title
    except Exception:
        # 失敗したら、純粋に先頭20文字を使う
        return first_user if len(first_user) <= 20 else first_user[:20] + "…"

# ====== 表示機能 ======

def normalize_text(text: str) -> str:
    """LLM出力内の簡単なHTML改行タグを実際の改行に変換する"""
    if not isinstance(text, str):
        return ""
    return (
        text.replace("<br>", "\n")
            .replace("<br/>", "\n")
            .replace("<br />", "\n")
    )

# ====== Streamlit アプリ本体 ======

def main():
    st.set_page_config(
        page_title="Local RAG Chat",
        page_icon="💬",
        layout="wide",
    )

    ensure_chats_dir()

    # ---- セッション初期化 ----
    if "current_chat_id" not in st.session_state:
        create_new_chat()

    if "messages" not in st.session_state:
        chat = load_chat(st.session_state.current_chat_id)
        if chat:
            st.session_state.messages = chat.get("messages", [])
            st.session_state.current_chat_title = chat.get("title", "新しいチャット")
            st.session_state.current_chat_created_at = chat.get("created_at")
        else:
            st.session_state.messages = [
                {
                    "role": "assistant",
                    "content": "こんにちは！ローカルファイルについて何でも聞いてください 😊",
                }
            ]

    # ---- サイドバー ----
    with st.sidebar:
        st.title("設定")

        top_k = st.slider("取得する文書数 (top_k)", 1, 20, 5)
        show_sources = st.checkbox("回答の根拠となった文書を表示する", value=True)

        st.markdown("---")
        st.markdown("**モデル設定**")
        st.text(f"LLM: {LLM_MODEL_NAME}")
        st.text(f"Embed: {EMBED_MODEL_NAME}")

        st.markdown("---")
        st.subheader("チャット履歴")

        if st.button("＋ 新しいチャット", use_container_width=True):
            create_new_chat()
            st.rerun()

        chats = list_chats()
        if chats:
            id_to_title = {c["id"]: c.get("title", c["id"]) for c in chats}
            ids = list(id_to_title.keys())

            try:
                current_index = ids.index(st.session_state.current_chat_id)
            except ValueError:
                current_index = 0

            selected_id = st.radio(
                "チャット",
                options=ids,
                index=current_index,
                format_func=lambda cid: id_to_title.get(cid, cid),
                label_visibility="collapsed",
            )

            if selected_id != st.session_state.current_chat_id:
                chat = load_chat(selected_id)
                if chat:
                    st.session_state.current_chat_id = selected_id
                    st.session_state.current_chat_title = chat.get("title", "新しいチャット")
                    st.session_state.current_chat_created_at = chat.get("created_at")
                    st.session_state.messages = chat.get("messages", [])
                    st.rerun()

            if st.button("🗑 選択中のチャットを削除", use_container_width=True):
                delete_chat(st.session_state.current_chat_id)
                st.rerun()
        else:
            st.caption("まだ保存されたチャットはありません。")

    # ---- メインエリア ----
    st.title("Local RAG Chat")
    st.caption("ローカルファイル + Ollama で Q&A")

    # メッセージ表示
    for msg in st.session_state.messages:
        role = msg.get("role")

        if role in ("user", "assistant"):
            with st.chat_message(role):
                st.markdown(normalize_text(msg.get("content", "")))

        elif role == "sources" and show_sources:
            sources = msg.get("sources", [])
            if sources:
                with st.expander("📁 参照した文書"):
                    for i, s in enumerate(sources, start=1):
                        st.markdown(f"**[{i}] {s.get('source', 'unknown')}**")
                        st.code(s.get("snippet", "")[:400])

    # ---- 入力受付 ----
    user_input = st.chat_input("質問を入力して Enter ...")

    if user_input:

        # ★ 修正ポイント：必ず sources_payload を用意しておく
        sources_payload = []

        temp_messages = st.session_state.messages + [{"role": "user", "content": user_input}]

        if st.session_state.get("current_chat_title", "新しいチャット") == "新しいチャット":
            new_title = generate_chat_title_from_messages(temp_messages)
            st.session_state.current_chat_title = new_title

        st.session_state.messages.append({"role": "user", "content": user_input})
        save_chat(
            st.session_state.current_chat_id,
            st.session_state.current_chat_title,
            st.session_state.messages,
        )

        with st.chat_message("user"):
            st.markdown(user_input)

        # ---- RAG回答 ----
        with st.chat_message("assistant"):
            with st.spinner("検索＆回答生成中..."):
                answer, docs = rag_answer(user_input, k=top_k)
                answer = normalize_text(answer)
                st.markdown(answer)

                if docs:
                    for d in docs:
                        sources_payload.append(
                            {
                                "source": d.metadata.get("source", "unknown"),
                                "snippet": d.page_content[:400],
                            }
                        )

                if show_sources and sources_payload:
                    with st.expander("📁 参照した文書"):
                        for i, s in enumerate(sources_payload, start=1):
                            st.markdown(f"**[{i}] {s['source']}**")
                            st.code(s["snippet"])

        # 応答メッセージ保存
        st.session_state.messages.append({"role": "assistant", "content": answer})

        if sources_payload:
            st.session_state.messages.append(
                {
                    "role": "sources",
                    "sources": sources_payload,
                }
            )

        save_chat(
            st.session_state.current_chat_id,
            st.session_state.current_chat_title,
            st.session_state.messages,
        )

        st.rerun()

if __name__ == "__main__":
    main()
