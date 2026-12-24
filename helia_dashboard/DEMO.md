# Evaluator demo (Windows PowerShell)

About 8 minutes. The live run takes 2 of them plugged in, 5 on battery.

## Before they arrive

1. **Plug the laptop in** and close other heavy programs. On battery each sandbox run takes about three times
   as long.
2. Start Docker Desktop. `uv run helia doctor` must print `"docker_engine": true`
   (`"api_key_set": false` is fine: it only looks for an Anthropic key).
3. Close every old dashboard terminal. If the port is still taken, run:

   ```powershell
   Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
     Where-Object { $_.CommandLine -match '-m helia_dashboard' } |
     ForEach-Object { Stop-Process -Id $_.ProcessId -ErrorAction SilentlyContinue }
   ```

4. Do the whole demo once.

## Start

Terminal 1, the dashboard:

```powershell
cd D:\Swaroop-D\Swaroop\helia
uv run python -m helia_dashboard --open
```

In the browser click **▶ Agent view**, the last item in the top menu, and press F11. It plays the
last finished run until a new one starts.

Terminal 2, the live run:

```powershell
cd D:\Swaroop-D\Swaroop\helia
uv run python -m helia_dashboard.trace run configs/live-demo.yaml --live --run-id demo-1
```

The page switches to it by itself within a few seconds. Esc leaves Agent view.
Use a new `--run-id` every time (`demo-2`, ...): an old one resumes and shows nothing new.

## What to say, in order

| On screen | Say |
|---|---|
| Dashboard home | Passing tests can still miss bugs. Helia plants small bugs, asks a model for tests that catch them, and measures the result. |
| Planted 20 bugs, sealed 6 | The model never sees the sealed six. They are the exam paper. |
| Baseline: 3 of 14 caught | This is what the project's own tests notice. |
| Round 1: `letter`, boundary | The policy picks the weakest code and a kind of bug. The model writes a test. |
| Sandbox, 3 runs | Generated code runs only in Docker: no network, no root, read-only. It must pass three times. |
| 6 of 14, then 10 of 14 | Each filled square is a planted bug a test now catches. |
| Round 3: test refused | The model misspelled a function name. Helia refuses the test and counts nothing from it. |
| Seal opened: 5 of 6 | The project's own tests alone caught 4 of 6. |
| Report | Coverage went from 43% to 83%. One seed and one small example: a demonstration, not evidence. |

## The model's answers are replayed

The answers for this config are saved in `.helia-cache`, so the run needs no internet or key. Docker, the
planted bugs and the scores are live. Say so. For fresh answers change `seeds: [0]` to `[1]` in the
config; that needs internet, and the numbers will differ.

The Gemini key is already saved on this laptop. On another one, set it first, off the projector:

```powershell
$env:HELIA_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
$env:NVIDIA_API_KEY = Read-Host "Gemini API key"
```

## If the live run fails

Press Esc, then **Emergency replay**. It is a recording of this same run, and it works even if the
dashboard stops, as long as the page is open.

## If they ask for more

- A real library: press Esc, pick `fdd71663c8f204bc` and press **▶ Agent view**. It is the toolz library
  with four arms. Every arm scores 2 of 3: its own tests already cover 91% of the code, and one round on
  ten mutants cannot separate the arms. The ten-seed campaign is designed for that.
- The code: `src/helia/controller` is the loop, `policy` the choice, `generator` the prompt, `executor` the sandbox.
- The tests: `uv run pytest -q`.

## Say this plainly

- The data is real; the cursor and zoom are animation.
- One seed cannot show that guided is better than the other arms.
- The Gemini dollar figures use placeholder prices. Do not quote them.
