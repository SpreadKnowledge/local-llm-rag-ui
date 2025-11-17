# Local RAG Chat (Ollama + Streamlit + LangChain)

ローカルPC上で動作する、ChatGPT風UIのRAGチャットアプリです。  
`data/` フォルダー以下に置いたPDF / PowerPoint / Word / Excel / テキストファイルをインデックス化し、  
Ollama上のローカルLLMで質問に回答します。

サイドバーにはChatGPTのようなチャット履歴一覧が表示され、  
各チャットごとに会話を保存・再開できます。

---

## 🔧 前提環境

このリポジトリは、以下の環境を前提としています。

- ホストOS: **Windows 11**
- **WSL2** が有効化されていること
- WSL2上で **Ubuntu**(推奨: 22.04以降)が動作していること
- Windows側に **NVIDIA GPUドライバー** および **CUDA** がインストール済みであること  
  (Ollamaで GPU推論を行う前提)
- Ubuntu (WSL2) 側で以下が利用できること
  - `python3`
  - `pip`
  - `make`
  - `curl`
  - `git`
- **Ollama** をWSL2内で動かすことができること  
  (Makefileから自動インストールも可能です)

> 💡 CPUだけでも動作はしますが、20Bクラスのモデル(`gpt-oss:20b` など)を扱う場合は  
> NVIDIA GPU + CUDAを強く推奨します。

---

## 🧱 構成概要

主な技術スタック:

- **Ollama**: ローカルLLM実行 (例: `gpt-oss:20b`)
- **LangChain + FAISS**: ベクトル検索(ローカルFAISSインデックス)
- **Streamlit**: Web UI(ChatGPT風チャット画面)
- **Python**: ドキュメント読み込み・分割・インデックス構築

対応ファイル形式(`data/` 以下に配置):

- `.pdf`
- `.pptx` (PowerPoint)
- `.docx` (Word)
- `.xlsx` (Excel)
- `.txt`
- `.md`

`data/` 以下の **サブフォルダもすべて再帰的に探索**されるため、  
階層構造を気にせずファイルを配置できます。

---

## 📁 ディレクトリ構造(例)

```
local_rag/
├── app.py             # Streamlitアプリ本体(ChatGPT風UI)
├── build_index.py     # ベクトルインデックス作成スクリプト
├── requirements.txt   # Python依存パッケージ
├── Makefile           # セットアップ & 実行用
├── data/              # ★ RAG対象となるファイルを入れるフォルダ
├── vector_store/      # ★ 生成されたFAISSインデックス(自動生成)
└── chats/             # ★ チャット履歴JSON(自動生成)
```

- `data/` にPDF / PPTX / DOCX / XLSX / TXT / MDを入れておくと、それらをまとめてインデックス化します。
- `vector_store/` は `build_index.py` 実行時に自動生成されます。
- `chats/` には各チャットスレッドがJSONとして保存されます。  
  (アプリからはChatGPT風UIで履歴を参照できます)

---

## 🚀 クイックスタート(Makefile利用)

### 0. リポジトリのクローン

```bash
git clone https://github.com/SpreadKnowledge/local-llm-rag-ui.git
cd local-llm-rag-ui
```

### 1. RAG対象ファイルを配置（エクスプローラーから手動コピーも可）

```bash
mkdir -p data
# ここにPDF / PPTX / DOCX / XLSX / TXT / MDなどをコピー
cp /path/to/your/docs/*.pdf data/
```

`data/` 以下にサブフォルダがあってもすべて再帰的に処理されます。

### 2. 初期セットアップ(Ollama + venv + 依存関係)

```bash
make setup
```

これにより以下が実行されます:

- Ollamaのインストール(未インストール時のみ)
- 必要なモデルのダウンロード
  - `gpt-oss:20b`
  - `nomic-embed-text`
- `venv/` 仮想環境の作成
- `requirements.txt` のインストール

> ⚠️ Ollamaインストール直後は、いったんターミナルを開き直す必要がある場合があります。  
> `ollama list` が正常に動くことを確認してください。

### 3. ベクトルインデックスの作成

```bash
make index
```

`data/` 以下の対応ファイルをすべて読み込み、  
Ollamaの `nomic-embed-text` 埋め込みモデルを使ってベクトル化し、  
`vector_store/` にFAISSインデックスとして保存します。

> 💡 インデックス作成時の埋め込み生成は、OllamaがGPUを利用していれば自動的にGPUで高速化されます。

### 4. アプリの起動

```bash
make run
```

コンソールに

```
Local URL: http://localhost:8501
```

などと表示されるので、Windows側のブラウザから `http://localhost:8501` を開いてください。  
(WSL2上で起動していても `localhost:8501` でアクセスできます)

---

## 🔄 個別ターゲットの実行

必要に応じてMakefileのターゲットを個別実行できます。

```bash
# Ollamaのインストール & モデルダウンロードのみ
make ollama

# 仮想環境の作成のみ
make venv

# 仮想環境への依存パッケージインストールのみ
make deps

# ベクトルインデックスの作成のみ
make index

# アプリの起動のみ
make run

# 仮想環境やキャッシュの削除
make clean
```

---

## 💬 アプリの使い方(UI概要)

**画面右側: ChatGPT風のチャット画面**

- 通常のChatGPTのように質問を送信すると、RAGによるコンテキスト付きでローカルLLMが回答します。

**画面左側(サイドバー):**

- `top_k`(類似文書の取得件数)の調整
- 「回答の根拠となった文書を表示」オン/オフ
- 「＋ 新しいチャット」ボタン
- チャット履歴一覧(自動生成されたタイトル)
- 「🗑 選択中のチャットを削除」ボタン

**🔖 チャットタイトル**

- 最初のユーザー発話内容をもとに、LLMが短い日本語タイトルを自動生成します。
- タイトルは `chats/` 以下のJSONに保存され、次回起動時もそのまま表示されます。

---

## ⚙️ カスタマイズ

### モデル名の変更

`app.py` の設定を変更することで使用するモデルを変えられます。

```python
EMBED_MODEL_NAME = "nomic-embed-text"
LLM_MODEL_NAME = "gpt-oss:20b"  # ここを ollama list にある任意のモデル名に変更
```

例:

```bash
ollama pull mistral:7b
```

としてから、

```python
LLM_MODEL_NAME = "mistral:7b"
```

に変更すると、そのモデルでチャットが動きます。

> ※ 埋め込みモデル(`EMBED_MODEL_NAME`)を変更した場合は、  
> 一度 `vector_store/` を削除して `make index` で再インデックスを行ってください。

---

## 🚀 GPU利用について

このアプリで行っているインデックス作成(`build_index.py`)やチャット回答時の埋め込み生成は、  
Ollama経由で実行されます。

OllamaがGPUを使う設定になっていれば、

- 埋め込み生成
- LLM推論

は自動的にGPUで高速化されます。

WSL2内で次のコマンドを実行し、GPUが見えているか確認できます。

```bash
nvidia-smi
```

また、OllamaがGPUを利用しているか確認するには、別ターミナルで

```bash
ollama run gpt-oss:20b "hello"
```

を実行しつつ `nvidia-smi` を監視してください。

---

## 🧹 クリーンアップ

仮想環境やPythonキャッシュを削除したい場合は:

```bash
make clean
```