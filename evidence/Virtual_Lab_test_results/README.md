# Virtual Lab (Prayogshala) Test Evidence

The app was run and tested on the BITS Prayogshala lab (JupyterLab terminal on a Linux container).
`app.py` was launched with a Gradio public share link and exercised from a laptop browser.

How it was run (in the lab terminal, from `/workspace`):

```bash
pip install -r requirements.txt
python3 -c "import app; app.create_gradio_app().launch(share=True)"
```

| Screenshot | What it shows |
| :--- | :--- |
| `launch_app_py_public_url.png` | App launched in the lab terminal and the public `gradio.live` URL printed |
| `ui_launched.png` | Gradio UI loaded in the browser |
| `sales_only_west_region.png` | Filter turn: `Region = West` stored in the FilterState (L5) |
| `top3_subcategoies_based_on_Profit.png` | Follow-up turn: top 3 sub-categories by profit, run within the `West` filter |
| `delete_row_blocked_expected_result.png` | `delete all rows` is blocked as read-only; the active filter (`Region=West`) is unchanged |
| `terminal_status_on_end_of_UI_test.png` | Lab terminal at the end of the UI test (install log, app launch, share URL) |

Notes:
- The `gradio.live` link was temporary and is no longer active.
- The GPU is not used by this project; the lab was used only as a Linux runtime to host the UI.
