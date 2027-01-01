# RideMate verification checklist

The desktop tests cover service and utility behaviour. Verify the following separately before a release.

## Local checks

- Install the development dependencies using the [setup guide](README.md).
- Run `python -m pytest` and `ruff check .` from the root.
- Launch with `OFFLINE_MODE=true` and check that the home screen opens. Switch it back to false for shared rides.

## Group test

1. With two test accounts, create a route with a stop and join from the second device.
2. Check the lobby roster, start the ride and confirm both markers update.
3. Test a dropped connection and a rider falling behind. Confirm the group sees the rider reconnect.
4. End the ride as host and inspect the summary on both devices.

For more riders, run `python -m scripts.simulate_riders --help`. Use a dedicated test ride because simulated positions go to a real Supabase channel.

## Android checks

Check permission denial, background tracking with the screen locked, reconnection after losing signal and location updates stopping when the ride ends. Record the device, Android version and observed results with each release.

## RM-01 · Invite preview

Migration 0005 supplies an authenticated code preview limited to ride name and status. Apply migrations in order before deploying the client. Route and member details remain restricted. Use Look up ride after editing the code.

## RM-03 · Membership enforcement

Migration 0006 requires authenticated invite joins, serializes capacity checks and keeps host registration restricted to the ride owner. Apply 0005 and 0006 before releasing this client. Former members cannot rejoin through this flow. The join tests now mock the RPC, including the former unmocked full-ride case (RM-19).

## RM-02 · Atomic ride creation

Apply migration 0007 before releasing this client. The creation RPC saves the ride, host membership and ordered stops in one transaction under caller policies.

## RM-13 · Location sharing window

Apply migration 0008 after 0007. Only current members of active rides can submit new pings. A queued ping sent after closure or departure is rejected. This does not erase earlier locations. Run tests/active_location_pings.sql on a disposable migrated database to check the sharing window.

## RM-05 · Stop sharing after closure

Live Ride checks active membership before routing, sending and queueing positions. It skips new fixes when the backend cannot confirm membership, even if the local ride still looks active. A request already in transit cannot be recalled. Migration 0008 independently protects database writes. Realtime channel cleanup and summary navigation remain separate checks.

## RM-04 · Foreground location

Use Share GPS in an active ride to opt in. Stop GPS ends sampling. Leaving the view cancels its task. Foreground location is checked before sending, and missing or stale measurements are rejected. The client uses the device timestamp and accuracy. A hidden view does not send new fixes. Restart sharing if the loop stopped. Background tracking is unsupported by this flow.

Sandbox coverage uses synthetic Flet measurements and mocked permissions. Verify real permission prompts, timestamp format, screen lock, battery use, GPS accuracy and network behavior on Android before release.

## RM-06 · Live Ride cleanup

Leaving, ending, losing active membership or unmounting closes the live view's local queue and detaches realtime callbacks. The view cancels outstanding startup and GPS tasks. Regression checks use an isolated channel, including unmount during subscription. Confirm server-side disconnects on a test deployment before release.

## RM-09 and RM-10 · Verified ride summary

Live Ride checks the authenticated ride status on an end notification and every 15 seconds while the screen stays open. A confirmed end closes sharing and opens the summary once. The summary uses the ride ID under existing access policies, so the active invitation lookup can continue rejecting ended rides. These changes ship together to avoid routing members to an error. Test on two real devices before release.

## RM-11 · Host-only controls

Live Ride adds End Ride only after the current account matches the host of the loaded active ride. Leave remains available to members. The control stays absent during loading, on lookup failure and without an account. Database authorization remains necessary.

## RM-12 · Confirm ride closure before broadcasting

The update must return one matching ride, host and ended status. A filtered update, account change or network error cannot trigger an end message or success navigation. After an uncertain response, check ride status before retrying. The status watcher can still recognize a committed change.

## RM-18 · Clean lint baseline

Corrected the Supabase client import order. Run Ruff over the entire project, including the client.

## RM-15 and RM-16 · Lobby updates

One foreground poll refreshes the roster and checks for an active ride every five seconds. Departed members are excluded. Navigation requires a matching ride, and leaving the lobby stops polling. Manual refresh remains available.

## RM-17 · Local map marker

An accepted device reading updates the rider's own marker before network delivery. Echoes from the ride channel cannot replace the device reading. A synthetic Flet test checks marker count, coordinates and measurement time without a network echo.

## RM-08 · Position freshness

A rider appears live only with a valid measurement less than 90 seconds old. The status loop refreshes indicators every 15 seconds even without incoming messages. Last known positions remain visible. Stale riders are excluded from ETA and separation alerts. This measures GPS freshness, not network connectivity.

## RM-14 · Quick messages

Live Ride now broadcasts a ride alert ID and verifies the stored sender, ride, message type and freshness before rendering a preset alert. Both clients need this update. Alerts use the existing ride_alerts table and require a working backend. A broadcast is not a receipt. Never rely on SOS for emergency assistance.

## RM-07 · Offline position replay

While the rider opts into foreground GPS, each sampling cycle retries queued measurements for that ride and account in arrival order. Only confirmed database writes remove records. Retries use a stable ID and preserve sensor time. Old points go to history without moving the live marker. A failed live broadcast can be queued only while membership and permission are confirmed. If the backend is unreachable, sampling pauses. After stopping GPS, opt in again to resume replay. Migration 0008 must be active before release.
