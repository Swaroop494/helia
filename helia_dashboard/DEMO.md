# Evaluator demo (Windows PowerShell)

## Before they arrive

1. Start Docker Desktop and wait until it says it is running.
2. Close every old dashboard terminal. If the port is still taken, run:

   ```powershell
   Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
     Where-Object { $_.CommandLine -match '-m helia_dashboard' } |
     ForEach-Object { Stop-Process -Id $_.ProcessId -ErrorAction SilentlyContinue }
   ```

3. Make the backup run (synthetic, no key, no Docker). Note the folder it prints.

   ```powershell
   cd D:\Swaroop-D\Swaroop\helia
   uv run helia run configs/demo.yaml
   ```

4. Rehearse the live run below once.

## Terminal 1: dashboard

```powershell
cd D:\Swaroop-D\Swaroop\helia
uv run python -m helia_dashboard --open
```

It shows the newest run. **▶ Agent view** is the last item in the top menu.
To show a particular run: `uv run python -m helia_dashboard runs/<run-id> --open`.

## Terminal 2: live run

```powershell
cd D:\Swaroop-D\Swaroop\helia
$env:HELIA_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
$env:NVIDIA_API_KEY = Read-Host "Gemini API key"   # do this off the projector
uv run python -m helia_dashboard.trace run configs/live-demo.yaml --live --run-id demo-1
```

Use a new `--run-id` every time (`demo-2`, ...): an old one resumes and shows nothing new.
Model answers are cached, so for fresh calls change `seeds: [0]` to `[1]` in the config.

As soon as it starts, go to the browser and click **▶ Agent view**. It follows the run
marked RUNNING NOW. Esc leaves.

Plain Helia, without step-by-step view:

```powershell
uv run helia run configs/live-demo.yaml --live --run-id demo-plain
```

## If the live run fails

Terminal 2:

```powershell
uv run helia run configs/demo.yaml
```

Then in the browser open Agent view, press Esc, pick a `fake · complete` run and press
**▶ Agent view**. Say that it is synthetic; the banner says so too. **Emergency replay** works
even if nothing else does.

For real recorded results, pick `2c10d626ebb1a31a`: Docker on the toolz library, existing-tests
arm only. It shows a real mutated line and the real test that caught it.

## What to show, in order

1. Dashboard home: pipeline, mutants, scores, evidence.
2. Agent view on the live run: region chosen, model writes a test, sandbox reruns, mutants
   scored, policy updated, held-out mutants opened, report.
3. The recorded toolz run: the mutated line and the failing test.
4. Terminal 2: the run folder it printed.

## Say this plainly

- The data is real; the cursor and zoom are animation.
- Held-out mutants are never shown to the model.
- Generated tests run only inside Docker, with no network.
- One seed and a toy repo: a demonstration, not evidence that guided is better.
