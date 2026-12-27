# One task per Docker sandbox

Use a dedicated Linux development host with Python 3.10+, Git, a **local Docker Engine 28+** supporting isolated internal bridges, BuildKit and the standard Unix socket. Keep this trusted Callista checkout separate from the application. This directory is template-only. No setup runs on bootstrap.

## Start a task

From the Callista root, use a short lowercase name for each independent task.

```sh
box() { python3 infra/sandbox/box.py "$@"; }
box build
box create shelf ../books
box ports shelf
```

Review the source commit for secrets first. Only committed HEAD is archived. Git export attributes apply. Dirty changes, history, remotes and host config stay behind. Common credential filenames, symlinks and submodules abort creation. This cannot detect arbitrary secrets in source or examples. The worker initializes a fresh branch with a local baseline tag. Uncommitted host files are never synchronized.

Choose **one** provider. Sign in inside the disposable environment with a separate, revocable development account. Never copy a host login, SSH key or production secret. All code running in this worker can read its login and spend its quota. Set limits at the provider. If login needs another endpoint, investigate the specific endpoint before editing gateway.py and rebuilding. A browser callback to container localhost may need a manual code or device login.

```sh
box login shelf codex
box run shelf codex 'Implement the empty state. Run the project checks and commit locally.'
# Alternatively, in its own task
box create covers ../books
box login covers claude
box run covers claude 'Test the cover layout, fix clipping and commit locally.'
```

The direct launchers opt into provider permission bypass inside the worker for a single prompt with a 90-minute timeout. Use them only for reviewed inputs. Watch the exit code and inspect the result. An agent's success message does not prove it passed tests. In a bootstrapped app you can also run `box spec shelf codex docs/specs/01-books.md` for an approved spec. That delegates to the existing Callista runner, which keeps its own checks, approvals and nested sandbox requirements. Docker seccomp or user namespace restrictions may prevent nested sandboxing. Do not grant privileged mode to fix that.

## T3 and app previews

`box t3 shelf` starts T3 in the foreground. Leave it running. In another host terminal run `box ports shelf`. Forward the **second** port over SSH, for example `ssh -N -L 3773:127.0.0.1:49155 user@your-tailnet-host` if that port is 49155. Open http://127.0.0.1:3773 and use the pairing details from T3. Keep the pairing URL private. The first port is for the app. Select the provider you authenticated inside this worker. Use the thread permission selector for full access only in this sandbox. T3 may still request decisions or external tool authorization. Each task gets its own T3 state. Avoid simultaneous writers to the same checkout.

Verified against [T3 v0.1.18 server flags](https://github.com/pingdotgg/t3code/blob/v0.1.18/apps/server/src/cli/serverFlags.ts), [Codex adapter](https://github.com/pingdotgg/t3code/blob/v0.1.18/apps/server/src/orchestration-v2/Adapters/CodexAdapter.ts) and [Claude adapter](https://github.com/pingdotgg/t3code/blob/v0.1.18/apps/server/src/orchestration-v2/Adapters/ClaudeAdapter.ts). A provider instance can share a Codex app-server across threads. Claude's SDK also needs the correct working directory, permissions and executable. Running T3 beside both CLIs keeps their paths, terminal, Git and native protocol handling together. No host T3 settings are changed. Source checks cannot verify a particular subscription or installed version.

Run `box shell shelf`, install dependencies from the project lockfile and start the app on 0.0.0.0 port 3000 inside the worker. For Vite use `npm ci && npm run dev -- --host 0.0.0.0 --port 3000 --strictPort`. From another terminal run `box smoke shelf 'Shelf'` to check the page in Chromium. Omit the text to check HTTP status, rendered body and uncaught page errors. Run the project's own functional Playwright suite as well. Use synthetic data.

After host approval, `box preview shelf 8443` starts a dedicated foreground Caddy process. It binds only the current Tailscale IPv4 address and proxies the app over HTTPS. Use the printed .ts.net URL. Choose a different high port per task. This requires MagicDNS, tailnet HTTPS certificates, Caddy with Tailscale support and permission for the user to fetch a certificate from tailscaled. Restrict the chosen port to your own devices using tailnet grants before starting. No Funnel, Serve reset, host Caddy reload or firewall change is involved. Stop with Ctrl+C **before** destroying or restarting a sandbox so a reused port cannot serve a different task. The preview strips cookies and Authorization, so use a local tunnel for login tests. Use a dedicated preview node and browser profile. Cookies can span ports. Do not host sensitive sites on this hostname.

## Review and clean up

```sh
box shell shelf  # review git status, git branch and test results, then exit
box export shelf ../shelf.patch
git -C ../books apply --stat ../shelf.patch
git -C ../books apply --check ../shelf.patch
```

Export requires clean tracked files and no untracked nonignored files. Only the current branch's committed delta is included. Check for other branches, failed milestones, ignored files and test artifacts before removal. Treat the patch as untrusted input. Review every file, particularly hooks, CI, dependency scripts and credentials. Verify the printed source SHA against your checkout. Apply reviewed changes on a new trusted branch, run checks and submit a PR from outside Docker. Never let the worker publish or merge. Stop preview and T3, revoke the development session, then run `box destroy shelf --discard`. This permanently removes both containers, the worker's anonymous home volume and task networks. After an interrupted cleanup use Docker inspect to verify the org.callista.task label before manually removing leftovers.

## Boundaries and checks

- The CLI uses a fresh Docker config and a narrow build context. Both containers run unprivileged with read-only roots, limited CPU, memory and process counts. The worker writes its own home and temp space. A separate gateway joins the isolated bridge and an uplink. Only app and T3 ports publish on host loopback. Other local users may reach them.
- HTTPS CONNECT is limited to the exact domains in gateway.py and public IPv4 destinations. Clients must support HTTPS_PROXY. Direct connections, other registries, external assets, GitHub pushes and some OAuth or telemetry flows may fail. The proxy cannot inspect encrypted traffic. Allowed services can still receive data. Docker shares the host kernel and volumes can fill the disk. Use a disposable VM for hostile code. Use a dedicated disk quota and monitor capacity.
- Run `python3 infra/sandbox/test_box.py` locally. On a disposable Docker host run `box build` then `python3 infra/sandbox/integration.py`. The build checks CLI options and real Chromium success, HTTP failure and JavaScript failure. Integration validates Caddy configuration, starts T3 and exercises a throwaway Git app, denied egress, the loopback preview, browser assertion, patch export and removal without provider logins. Before adoption, test each provider with a trivial edit, check T3 pairing and confirm preview access from an allowed device and denial from an unauthorized device.
- [ruleset.json](ruleset.json) is an optional GitHub branch ruleset payload. Review existing protections first. It requires check and sandbox jobs, a second reviewer, resolved conversations and an up-to-date branch. A solo author cannot approve their own PR. Adjust job names for other repositories and arrange a reviewer before enabling. Only after explicit authorization, a repository admin can use `gh api --method POST repos/OWNER/REPO/rulesets --input infra/sandbox/ruleset.json` once from a trusted machine. This tool never applies it. Keep production deployment credentials behind separate environment approval.
