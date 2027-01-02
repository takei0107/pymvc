# 開発ガイド

## プロジェクト構成

- `src/pymvc/` はMVCフレームワーク本体です。公開シンボルは`__init__.py`で明示的にimportし、`__all__`にも登録してください。
- `tests/` には機能ごとのpytestテストがあります。実装の変更に合わせて、関連する正常系・異常系テストも更新してください。
- `runtime/` は組み込みHTTPサーバーなどの実行環境コードです。
- `features.md` は機能一覧です。状態を更新する場合は、実装と一致させてください。
- 機能追加や仕様変更を行った場合は、開発ルールやテスト方針への影響を確認し、必要な内容をこの`AGENTS.md`にも追記・修正してください。

## 主なモジュール

- `router.py` はHTTPメソッドとパスからController/actionを解決し、URLパラメータを抽出します。
- `action.py` はControllerのaction呼び出しと、デコレータによる引数注入を扱います。`dispatcher.py` がControllerの生成とメソッド実行を担当します。
- `module.py` はアプリケーションModuleの木構造を扱い、循環importを検出します。`pymvc.py` はController登録、HTTPリクエスト処理、Middleware、View、Headersをまとめます。
- `cookie.py` はCookie、CookieBuilder、CookieHolderを提供します。`session.py` はSession、Driver、Manager、SessionContextを提供します。
- `PyMVCApplication`の初期化と`run()`には`SessionManagerConfig`が必要です。Session設定を省略した場合は既定設定が使われ、複数設定を渡すとSessionFacadeが各設定に対応するManagerを保持します。

## テスト

venvを使い、プロジェクトルートから実行します。

```bash
.venv/bin/python3 -m pytest
.venv/bin/python3 -m pytest tests/test_router.py
```

既存テストはRouter、Action、Dispatcher、Controller、Module、Middleware、HTTPリクエスト／レスポンス、View、Logger、Cookie、Session、PyMVCApplicationを対象にしています。変更範囲に応じて関連テストを実行し、広い影響がある変更では全テストを実行してください。

## テスト作成時の注意

- パスの解決ではHTTPメソッド別ルート、重複登録、URLパラメータ型、完全一致を確認してください。
- Action／Dispatcherでは引数の注入と転送、戻り値型、引数不整合、呼び出し例外を確認してください。
- Middlewareでは登録順、後処理時の逆順、途中例外とリクエスト処理例外による後続処理の停止を確認してください。
- Headersは同じキーの複数値を保持します。順序保証がない集合ベースの結果は、順序に依存しない比較を使ってください。Cookieのbool属性はParams内で`None`値として表現されます。
- CookieのSameSiteとPartitionedはPythonバージョンで処理が分岐します。バージョン分岐は`sys.version_info`をmonkeypatchして確認してください。
- SessionではNEW／ACTIVE／INVALIDATED、期限切れ、属性操作、Driverの重複・未登録、SessionContext終了時の保存・更新・削除を確認してください。時刻依存テストはmonkeypatchで制御し、sleepに依存させないでください。
- `PyMVCHTTPRequest`の生成には`SessionContext`引数が必要です。セッションを使わないテストでは`sess_ctx=None`を明示してください。

## コードスタイル

- `pyproject.toml`に従い、Ruffの行幅は80文字、文字列quoteはsingle quoteにします。
- lintは次のコマンドで確認します。

```bash
ruff check src/pymvc tests
```

- 公開APIや型ヒントを変更した場合は、利用箇所、パッケージの明示import、`__all__`、関連テストをまとめて確認してください。
