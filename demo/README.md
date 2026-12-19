# Private signup preview

Use only fictional data and a unique temporary password. Run a single worker in a separate process from the backend directory with the backend dependencies installed.

```sh
python -m uvicorn server:app --app-dir ../demo --host 127.0.0.1 --port 4197 --no-access-log
```

Open http://localhost:4197/signup in a browser. Use localhost or HTTPS because the inbox cookie is secure. Select a language, request an invitation and open it here. The demo supplies an approved address and replaces email delivery in this process. Suma handles password setup and authentication. Start over signs out and assigns a new address. It does not delete previous books.

Each process has its own temporary SQLite database, uploads and 256 preapproved synthetic addresses. Restarting resets the demo. No paid extraction. Never deploy this runner as the production app.

With Playwright and Chromium available, run `PORT=4197 node demo/check.cjs` from the project root. Set CHROMIUM to override /usr/bin/chromium and SCREENSHOT_DIR to redirect screenshots.
