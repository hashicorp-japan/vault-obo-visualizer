# Vault ネイティブ AI Agent 委任デモ（OBO / RAR）

人間が AI Agent に代理（On-Behalf-Of / OBO）を委任し、**HashiCorp Vault Enterprise の
OAuth Resource Server（Native AI Agent Support）** がリクエストごとに

```
permitted = subject baseline  ∩  agent ceiling  ∩  RAR
```

を評価する様子を GUI で可視化するデモです。許可されれば **実 PostgreSQL の動的資格情報**や KV
シークレットが払い出され、範囲外は Vault が `403` で拒否します。判定は broker ではなく **Vault 自身**
が行い、GUI では JWT の生値・デコード、Vault API トレース、監査ログを確認できます。

## 前提

このデモは **Vault Enterprise の Native AI Agent Support** を使います。次の 2 点は **用意済み** で
あることを前提とし、本 README では取得・インストール手順を扱いません。

1. **Vault Enterprise `2.0.3-ent` 以上**（Native AI Agent Support 対応ビルド）がインストール済みで、
   `vault` コマンドが PATH にあること。`vault version` で確認できます。
2. **Vault Enterprise のライセンスが環境変数で設定済み** であること。Vault が自動読み込みする次の
   いずれかを使います（起動スクリプトはこの環境変数を継承します）。
   - `VAULT_LICENSE` … ライセンス文字列そのもの
   - `VAULT_LICENSE_PATH` … `.hclic` ファイルへの絶対パス

   ```bash
   # 例（どちらか一方。シェルの ~/.zshrc / ~/.bashrc に入れておくと便利）
   export VAULT_LICENSE_PATH="/path/to/vault.hclic"
   # もしくは
   export VAULT_LICENSE="$(cat /path/to/vault.hclic)"
   ```

   > 補足: 上記が未設定でもリポジトリ直下に `vault.hclic` があればフォールバックとして読み込みます
   > （`.gitignore` 済みで公開されません）。公開アプリとしては環境変数方式を推奨します。

そのうえで、OS ごとに **Docker**（PostgreSQL 16 コンテナ用）、**Python 3.11 以上**、
**Node.js 18 以上** / npm、**git** を用意します（手順は次章に含まれます）。

---

## セットアップ（ゼロから）

`make demo` が **Postgres(コンテナ) → Vault(dev) → broker(:8000) → bootstrap → GUI(:5173)** を
一括起動します。異なるのは「どこからアクセスするか」だけです。

| 環境 | バインド | アクセス先 | 切り替え |
|------|----------|-----------|----------|
| **macOS** | `127.0.0.1`（loopback） | ローカルブラウザで `http://127.0.0.1:5173` | 既定 |
| **Amazon Linux 2023** | broker/GUI を `0.0.0.0` で公開 | 手元ブラウザで `http://<パブリックIP>:5173` | `PUBLIC_HOST=<パブリックIP>` |

いずれも **Vault(:8200) と Postgres(:5432) は loopback のまま** です（ブラウザは broker だけと通信し、
broker だけが Vault と通信するため、外部に出すのは broker と GUI のみ）。

### A. macOS（ローカル / localhost）

```bash
# 0) 前提ツール（未導入なら）。Homebrew を使う例。Docker は Docker Desktop か colima のどちらか
brew install python@3.11 node git
brew install colima docker   # Docker Desktop を使う場合は不要
colima start                 # Docker Desktop を使う場合は不要

# 1) 取得
git clone <your-repo-url> vault-demo
cd vault-demo

# 2) 依存インストール（venv + npm）
make setup
#   python3 が 3.11 未満なら:  make setup PYTHON=python3.11

# 3) 一括起動（localhost）
make demo
```

起動後、ローカルブラウザで **http://127.0.0.1:5173** を開きます。`Ctrl+C` で broker/GUI/Vault を停止
（Postgres コンテナは残ります。`make pg-clean` または `docker rm -f vad-postgres` で削除）。

> `make demo` は Docker が動いている必要があります。停止していれば `colima start`（または Docker
> Desktop 起動）後に再実行してください。

### B. Amazon Linux 2023（0.0.0.0 で公開 / パブリックIP アクセス）

EC2 などの AL2023 インスタンス上で動かし、手元のブラウザから **パブリックIP** でアクセスします。
先に「[セキュリティ注意](#セキュリティ注意重要)」を必ず読んでください。

```bash
# 0) 前提ツール（AL2023）。既定の python3 は 3.9 のため 3.11 を「追加」で入れる
#    （既定の python3 を 3.11 に置き換えると dnf が壊れるので置き換えないこと）
sudo dnf install -y git docker python3.11 python3.11-pip nodejs npm make
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"    # 反映のため一度ログインし直す（または newgrp docker）

# 1) 取得
git clone <your-repo-url> vault-demo
cd vault-demo

# 2) 依存インストール（venv は python3.11 で作る）
make setup PYTHON=python3.11

# 3) 一括起動（0.0.0.0 で公開）。PUBLIC_HOST にこのインスタンスのパブリックIPを指定
PUBLIC_HOST=<パブリックIP> PYTHON=python3.11 make demo
```

起動後、手元のブラウザで **http://\<パブリックIP\>:5173** を開きます。GUI は同じパブリックIPの
broker(:8000) を自動的に呼びます（`PUBLIC_HOST` から `VITE_BROKER_URL` を導出）。`Ctrl+C` で停止。

- **セキュリティグループ / ファイアウォール**: インバウンドで **TCP 5173 と 8000** を **自分のIPからのみ**
  許可します（`8200` と `5432` は開けない）。全開放は厳禁です。
- パブリックIPを自動取得したい場合（IMDSv2）:

  ```bash
  TOKEN=$(curl -sX PUT "http://169.254.169.254/latest/api/token" \
    -H "X-aws-ec2-metadata-token-ttl-seconds: 60")
  export PUBLIC_HOST=$(curl -s -H "X-aws-ec2-metadata-token: $TOKEN" \
    http://169.254.169.254/latest/meta-data/public-ipv4)
  PYTHON=python3.11 make demo   # 上で取得した PUBLIC_HOST を使って起動
  ```

## 登場人物（実物とモック）

主役の **Vault Enterprise は実物** で、OBO/RAR トークンを実際に検証・認可し、実 PostgreSQL へ動的資格情報を
発行します。その周辺（IdP・認可サーバ・承認 UI など）は、流れを見せるための **モック** です。

| 登場人物 | 区分 | 概要（実運用での例） |
|----------|------|----------------------|
| **Vault Enterprise**（OAuth RS + Agent Registry） | 実物 | 主役。JWT 検証・identity 解決・`subject ∩ ceiling ∩ RAR` 判定・動的資格情報の発行を実際に行う |
| **PostgreSQL** | 実物 | 実 DB。許可時に動的ロールで実際に接続・SELECT できる |
| **IdP**（ユーザー認証 / ID トークン発行） | モック | 実運用では Microsoft Entra ID・Okta など |
| **認可サーバ / Token Exchange**（OBO・RAR 発行） | モック | RFC 8693。実運用では Okta・Auth0・Entra など |
| **承認ポップアップ**（人間の委任同意） | モック | 実運用では Okta Verify・Entra の承認プロンプトなど |
| **AI Agent**（`credit-agent`） | モック | 委任を受けて動くエージェント役。実運用では実際の AI エージェント / アプリ |
| **人間ユーザー**（`rm-alice` / `rm-carol`） | デモ用 ID | 委任元の人間。実運用では IdP 上の実ユーザー |
| **broker (FastAPI) / GUI (React)** | デモ基盤 | 上記モックを束ね、Vault にトークンを提示して全体を可視化する土台 |

## 認可モデル（OBO / RAR のコア）

OBO では `sub`=人間 / `act.sub`=Agent（RFC 8693）の委任 JWT に **RAR（RFC 9396 `authorization_details`）**
を付けて Vault に提示し、Vault が `subject baseline ∩ agent ceiling ∩ RAR` を評価します。

![認可モデル: permitted = subject baseline ∩ agent ceiling ∩ RAR（3つの積集合だけが許可される）](images/authorization-model.svg)

| 主体 | 種別 | ポリシー | 読める範囲 |
|------|------|----------|-----------|
| `rm-alice` | human (subject) | `human-baseline` | `database/creds/credit-reader` + `secret/data/credit/*` |
| `rm-carol` | human (subject) | `human-limited` | `secret/data/credit/scoring-api` のみ |
| `credit-agent` | agent (actor) | ceiling=`agent-ceiling` | `database/creds/credit-reader` + `secret/data/credit/scoring-api`（baseline 無し） |

- **subject**（人間の baseline）… 委任元が本来持つ権限。
- **ceiling**（Agent の上限）… Agent に許される最大範囲。委任経由でもこれを超えられない。
- **RAR**（この要求で委任する範囲）… リクエストごとに絞り込む動的スコープ。

3 つの積（AND）なので、どれか 1 つでも外れれば拒否されます。

## 仕組み（要点）

```
Browser (GUI :5173) → FastAPI broker (:8000) → Vault Enterprise (:8200) → PostgreSQL / KV
                       OBO/RAR JWT を発行        OAuth RS が検証・認可（判定主体）
```

- broker は署名付き JWT（`sub`=人間, `act.sub`=Agent, `aud=vault`, `authorization_details`=RAR）を組み立て、
  **`X-Vault-Token` ヘッダで Vault に「提示」するだけ**（ログイン不要・リクエスト毎に検証）。
- Vault の OAuth Resource Server が JWKS で署名検証し、`external_id` バインディングで identity を解決、
  Agent Registry の ceiling を適用して `subject ∩ ceiling ∩ RAR` を判定する。**判定を下すのは Vault**。
- 許可時は Database Secrets Engine が PostgreSQL 上に短命ロールを作り、**本物の動的資格情報**を発行
  （TTL 失効でロールごと削除）。KV は実シークレットを返す。
- **direct フロー**（`act` 無しで Agent 単独）は Agent の baseline（空）で評価され、委任が無ければ拒否。

## デモ手順（シナリオ）

左のプリセット `S1`〜`S5` と `direct` を順に実行します（「▶ ステップ実行」/「⏩ 一括実行」）。

| # | 操作 | 期待 | 決め手のゲート |
|---|------|------|-----------|
| S1 | OBO: rm-alice → DB creds | ✅ 許可 | subject ✓ / ceiling ✓ / RAR ✓ → **実DB資格情報** |
| S2 | OBO: rm-alice → internal (ceiling 外) | ⛔ 拒否 | **agent ceiling ✗** |
| S3 | OBO: rm-alice → scoring (RAR 外) | ⛔ 拒否 | **RAR ✗** |
| S4 | OBO: rm-carol → DB creds | ⛔ 拒否 | **subject baseline ✗** |
| S5 | OBO: rm-alice → scoring（RAR 内） | ✅ 許可 | subject ✓ / ceiling ✓ / RAR ✓ → **実KVシークレット** |
| direct | 直接: credit-agent 単独 → DB creds | ⛔ 拒否 | **baseline 無し** |

各実行で、フロー図・JWT の生値/デコード・Vault の判定（200/403）と 3 ゲート内訳・API トレース・
監査ログが画面に表示されます。

## テスト

```bash
make test    # server(pytest) + web(vitest)
make smoke   # 起動中の broker にシナリオ S1〜direct を流し Vault の判定を検証
```

ネイティブ連携テストは Vault と broker が起動しているときのみ実行され、そうでなければ自動 skip します。
`scripts/native_check.py` は Vault 単体でネイティブ解決を確認する自己完結チェックです。

## セキュリティ注意（重要）

このデモは **教育用** です。**dev-mode Vault + root トークン + デモ用署名鍵** を使い、broker / GUI に
**認証がありません**。公開範囲は最小限にしてください。

- **macOS（ローカル）**: すべて `127.0.0.1` にバインドされ、外部から到達できません（推奨）。
- **Amazon Linux 2023（パブリックIP）**: broker(:8000) と GUI(:5173) を公開します。必ず次を守ってください。
  - セキュリティグループ / ファイアウォールで **5173・8000 を自分のIPからのみ** 許可（`8200`/`5432` は非公開）。
  - **使い捨てのインスタンス** で動かし、デモが終わったら **破棄** する。
  - 実在の機密や本番シークレット、本番ライセンス運用には使わない（払い出される値はすべてデモ用）。
  - 認証・TLS が無いため、恒常運用や不特定多数への公開はしない。
- `vault.hclic`（ライセンス）/ `keys/*.pem` / 監査ログ / `.env` は `.gitignore` 済みで公開されません。
- 本番転用時は、実 IdP/AS、broker の認証認可、鍵管理（KMS/HSM）、監査保護、TLS が別途必要です。

## トラブルシュート

- **Docker が動いていない**: `make demo` は Postgres コンテナを使います。`colima start`（または
  Docker Desktop 起動）後に再実行してください。
- **Vault が起動しない / 機能が無い**: `vault version` が `2.0.3-ent` 以上か、ライセンス
  （`VAULT_LICENSE` / `VAULT_LICENSE_PATH`）が設定済みかを確認してください。
- **`403 no alias found` 等でネイティブ解決が通らない**: `external_id` バインディング（entity/alias の
  `external_id`=JWT の `sub`、alias の `issuer`=プロファイルの issuer、`mount_accessor`）を確認。
  `scripts/native_check.py` で切り分け可能。
- **ポート競合**: broker=8000 / GUI=5173 / Vault=8200 / Postgres=5432（`VAULT_ADDR` / `VITE_BROKER_URL` /
  `PG_CONTAINER` で変更可）。
- **AL2023 でパブリックIPから繋がらない**: セキュリティグループで 5173・8000 を開放したか、`PUBLIC_HOST`
  を付けて起動したかを確認。DNS ホスト名で開く場合は `web/vite.config.js` の `server.allowedHosts` に
  追加してください（生の IP アクセスは既定で許可）。
