# Running the private portal pilot

The hosted overview, queue and calendar are at [Seine Lab](https://seine-lab-portal.astuteswan39.chatgpt.site). The companion Sites repository contains the Worker and browser source. The connector runs on the lab node and reads the existing private monitor's queue feed and the lab calendar. See the [portal plan](lab-portal.md) for later stages.

Launch `bin/lab-portal-sync --background` once in the managed allocation. Supply a one-line JSON object on standard input with the keys `portal` and `queue` and their respective owner-private Sites service credentials. Interactive input is hidden. Retrieve credentials through the owner's Sites integration and deliver them in memory. Use the direct foreground mode with a credential provider if the allocation supervisor manages the process.

Run `bin/lab-portal-sync --verify` with the same credential input to compare the hosted records with their two sources. If the queue is changing during verification, run again after the next upload. `--once` performs a single sync. The background process holds a per-account file lock, keeps credentials in memory and logs feed name, timestamp and counts in `~/.local/state/lab-portal/sync.log`. To stop it send TERM to the PID reported at startup. Restart it with credentials after a new allocation begins.

Calendar is sampled every five minutes. Queue is relayed at most a minute behind its original collector under normal operation. The relay checks for manual refresh requests every twenty seconds. Calendar can refresh immediately on the next check. Queue waits for a scheduler observation made after the request. A source failure leaves its last good hosted data accessible.
