SHELL := /bin/bash

# ==== 設定 ====
PYTHON ?= python3
VENV_DIR := venv
VENV_BIN := $(VENV_DIR)/bin
REQUIREMENTS := requirements.txt

# Ollama で使うモデル
# 必要に応じて変更してください（app.py / build_index.py と合わせる）
OLLAMA_MODELS := gpt-oss:20b nomic-embed-text

# ==== メインターゲット ====

.PHONY: all setup ollama venv deps index run clean

# 一通りまとめてやりたい場合:
#   make all
all: setup index run

# ① Ollama インストール＆モデルダウンロード
ollama:
	@if command -v ollama >/dev/null 2>&1; then \
	  echo "[ollama] 既にインストールされています。"; \
	else \
	  echo "[ollama] Ollama をインストールします..."; \
	  curl -fsSL https://ollama.ai/install.sh | sh; \
	  echo "[ollama] インストールが完了したら、必要に応じてシェルを開き直してください。"; \
	fi
	@echo "[ollama] モデルの確認・ダウンロードを行います..."
	@for m in $(OLLAMA_MODELS); do \
	  if ollama list 2>/dev/null | awk '{print $$1}' | grep -qx "$$m"; then \
	    echo "  - $$m は既に存在します。"; \
	  else \
	    echo "  - $$m をダウンロードします..."; \
	    ollama pull "$$m"; \
	  fi; \
	done
	@echo "[ollama] セットアップ完了。"

# ② venv 作成
$(VENV_DIR):
	@echo "[venv] 仮想環境を作成します: $(VENV_DIR)"
	$(PYTHON) -m venv $(VENV_DIR)
	@echo "[venv] 作成完了。"

venv: $(VENV_DIR)

# ② venv に requirements をインストール
deps: venv
	@echo "[deps] pip をアップグレードします..."
	$(VENV_BIN)/pip install --upgrade pip
	@echo "[deps] requirements.txt をインストールします..."
	$(VENV_BIN)/pip install -r $(REQUIREMENTS)
	@echo "[deps] 依存関係のインストールが完了しました。"

# ③ インデックスの作成
index: deps ollama
	@echo "[index] ベクトルインデックスを作成します..."
	$(VENV_BIN)/python build_index.py
	@echo "[index] インデックス作成が完了しました。"

# ④ アプリの起動
run: deps
	@echo "[run] Streamlit アプリを起動します..."
	$(VENV_BIN)/streamlit run app.py

# 一括セットアップ（ollama + venv + deps）
setup: ollama deps
	@echo "[setup] 基本セットアップが完了しました。"

# お掃除
clean:
	@echo "[clean] 仮想環境とキャッシュを削除します..."
	rm -rf $(VENV_DIR)
	rm -rf __pycache__ */__pycache__
	@echo "[clean] 完了しました。"
