# Local browser portal

Open a terminal **inside the virtual desktop on the node running the browser**. From that terminal run

```bash
lab portal --browser
```

Click **Open** in the desktop dialog within 30 seconds. Your new tab signs in automatically. The server runs in the background on the same node. Once the prompt returns, you can reuse or close the terminal. The printed portal URL alone opens a sign-in page.

If the browser cannot open the temporary file or your desktop blocks automatic sign-in, run `lab portal --serve` on the same node. Open the address it prints and enter the private, single-use code within 90 seconds. This command also returns the shell prompt.

Use **Refresh** to read the latest records. Overview, Queue, Calendar and Decisions also refresh every 20 seconds while visible. With the Slurm profile the server shares queue observations between tabs and requests only your local queue. The generic profile skips the scheduler. The browser uses the same lab data, card directories and local supply transactions as the [terminal dashboard](terminal.md).

## Commands

| Command | Behavior |
| --- | --- |
| `lab portal` | Open the terminal dashboard. No browser service starts. |
| `lab portal --browser` | Confirm on the desktop, start or reuse this node's local server and open a signed-in tab. |
| `lab portal supply --orders --browser` | Open directly to the order sheet. Other views use the same names as the terminal. |
| `lab portal --serve` | Start or reuse the server and print the URL and a fresh code in an interactive terminal. Open the URL manually. |
| `lab portal status` | Check local storage and whether a server is running for this lab on this node. |
| `lab portal stop` | Stop this lab's server for **all** its local tabs on this node. |
| `lab portal --browser --foreground` | Keep a new server attached to this terminal. Ctrl-C stops it. This option also works with `--serve`. |

Launch either browser mode directly from an interactive terminal. The launcher handles confirmation and sign-in before returning control, so omit shell backgrounding (`&`). The server stays within your current node and allocation. Ending the desktop session or allocation can stop it. No new scheduler job is submitted.

The site works with a recent browser and the Python standard library. The server listens on a random port on `127.0.0.1` only. Open the exact address printed in the terminal. A laptop's loopback address points to that laptop. If connecting over SSH, the terminal dashboard works directly. An approved SSH local forward can use the same port at both ends with the SSH connection terminating on the portal node. Keep both endpoints on loopback and leave the forwarding connection open.

## Desktop presence

Automatic opening requires a local X11 or Wayland display, a browser launcher and a positive response to Zenity or Python Tk. Missing displays, forwarded X11, known locked or inactive sessions, a missing confirmation program, cancel and timeout all prevent automatic opening. For a desktop without these tools, use `--serve` and open the printed URL manually. Neither installation nor a status check opens a window.

A virtual desktop can keep running after the viewer disconnects. An available display cannot establish human presence. When started with `--browser`, the server also checks the launching session's lock and activity hints every ten seconds if available through logind. A reported lock or inactive session stops that server. An existing server started with `--serve` stays independent of desktop state. Some desktop managers never report a disconnect. **Lock tab** before leaving a window, or stop the server before disconnecting to close access for all tabs. A disconnected viewer may leave the desktop visible to anyone who can resume that same session.

## Multiple tabs and saving

- One process serves one account, lab directory and node. Run `lab portal --browser` again to confirm and open another signed-in tab, or `lab portal --serve` for a new manual code. Repeated launches reuse the running server and return immediately. The first launch determines the server environment, desktop checks and foreground or background mode. Other nodes or accounts have separate servers.
- Each tab keeps its own access token in memory. Reloading signs out that tab. Hidden tabs cover their content and recheck access on return. Idle tabs lock after ten minutes. Polling does not extend access. The server exits when no valid tabs or pending sign-ins remain. If it has stopped, rerun the launch command.
- Save stock, plans, orders and receipts explicitly. Receiving adds one lot. A retry after an uncertain response uses the same operation ID. Stale inventory changes require review. Other tabs in the same browser can receive a change signal. Use **Refresh** for changes made through the CLI or another browser. Save drafts before refreshing, locking or leaving.
- **Tasks** can create, take, release and finish tasks without sending mail. **Clear** on Overview or Decisions dismisses the selected local reminder immediately.

## How desktop sign-in works

The launcher opens a temporary HTML file in the server's private directory. The file is readable only by your account. It submits a single-use ticket to the loopback server. The server removes the file, and the tab completes sign-in automatically. No secret is printed for `--browser` or included in the URL or launcher arguments.

An unused ticket expires after 90 seconds. The server removes unused files on expiry or normal shutdown. A crash invalidates outstanding tickets immediately. The next server for the same lab on this node cleans up any leftover files. If automatic sign-in fails, use `--serve` and keep the manual code private.

## Scope

The server serves a fixed set of local files and authenticated lab operations. It has no general file browser, command runner, public listener or external publisher. Session tokens stay out of URLs, cookies and browser storage. The control socket for issuing codes and stopping the server lives in a private per-account directory under node-local `/tmp`. Treat the account, desktop, browser profile, extensions, terminal scrollback and clipboard as trusted. This feature does not isolate processes running as the same OS user or enforce institutional data handling rules. The optional hosted lab-site kit remains separate.
