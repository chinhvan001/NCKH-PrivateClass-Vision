# HTTPS for the web admin (Caddy)

For deployment option A: camera AI, the backend and the web admin all run on one machine at the school and are used
inside the school network. `serve.py` (waitress) speaks plain HTTP on `127.0.0.1:8000` only. Caddy, on the same machine,
takes HTTPS on port 443 from the school network and passes each request to it, so passwords, login tokens and the live
camera view never cross the network in cleartext.

Certificates come from Caddy's own certificate authority (CA). No domain name and no internet connection are needed.
Each admin computer trusts the CA's root certificate once.

The teacher and parent apps are not affected: they talk to Firestore, not to the web admin.

## Install on the school server

Before you start:

- The server has a static IP address, or a host name in the school's DNS.
- The backend runs: `python serve.py` in `web-admin/backend`, with `WEB_HOST` left at its default `127.0.0.1`.
- `caddy.exe` for Windows amd64 is downloaded from <https://caddyserver.com/download> or
  <https://github.com/caddyserver/caddy/releases>.

In PowerShell opened with **Run as administrator**:

```powershell
powershell -ExecutionPolicy Bypass -File web-admin\backend\deploy\install_caddy.ps1 -Address 192.168.1.10 -CaddyExe C:\Users\<you>\Downloads\caddy.exe
```

`-Address` takes the IP address and/or host name that admins type in the browser, separated by commas
(`-Address "192.168.1.10, edutrack-server"`).

The script:

1. Copies `caddy.exe` to `C:\Program Files\Caddy`. Everything the service uses lives in this folder, which only
   administrators can change.
2. Creates `C:\Program Files\Caddy\data`, readable only by SYSTEM and Administrators. The CA's private key, the
   certificates and `caddy.log` live here.
3. Writes the [Caddyfile](Caddyfile) with your address to `C:\Program Files\Caddy` and checks it with `caddy validate`.
   If the check fails, it stops before touching the service.
4. Runs Caddy as the Windows service `EduTrackCaddy`: it starts with Windows and restarts after a crash. The script
   checks that port 443 really opens.
5. Opens ports 80 and 443 in the firewall, for the server's local network only. Port 80 only redirects to HTTPS. If
   the network is marked Public, the script prints the command that switches it to Private.
6. Trusts the root certificate on the server, copies it to `C:\Program Files\Caddy\EduTrack-Caddy-root.crt`, and
   prints its thumbprint.

## On each admin computer

1. Copy `EduTrack-Caddy-root.crt` from the server (USB stick or shared folder).
2. In PowerShell opened with **Run as administrator**:

   ```powershell
   Import-Certificate -FilePath .\EduTrack-Caddy-root.crt -CertStoreLocation Cert:\LocalMachine\Root
   ```

3. Check that the printed thumbprint matches the one the installer printed on the server. Do not import a file whose
   thumbprint differs: whoever made it could impersonate any website to this computer.

Chrome and Edge use the Windows certificate store. If Firefox still warns, set `security.enterprise_roots.enabled` to
`true` in `about:config`.

## Firebase and email links

- Firebase console > Authentication > Settings > **Authorized domains**: add the address, or Google sign-in fails.
- `web-admin/backend/.env`: set `FRONTEND_BASE_URL=https://<address>` so emailed links open the right page.

## Change the address or update Caddy

Run the installer again. It rewrites the configuration and restarts the service; leave out `-CaddyExe` unless you
update Caddy. Caddy's admin API is turned off (any program on the machine could reconfigure Caddy through it), so this
is the only way to change the configuration.

## Remove

```powershell
Stop-Service EduTrackCaddy; sc.exe delete EduTrackCaddy
Remove-NetFirewallRule -DisplayName "EduTrack Vision HTTPS (Caddy)"
Get-ChildItem Cert:\LocalMachine\Root | Where-Object Subject -like "*Caddy Local Authority*" | Remove-Item
Remove-Item -Recurse "C:\Program Files\Caddy"
```

Also remove the root certificate from every admin computer (the `Get-ChildItem ... | Remove-Item` line above).

## Notes

- Keep the server's administrator accounts few. Anyone who reads the CA's private key can impersonate any website to
  the admin computers that trust its root. Leave `C:\Program Files\Caddy\data` out of backups, or keep those backups
  where only administrators can read them. If the key may have leaked, remove the root from every admin computer,
  delete `C:\Program Files\Caddy\data` and install again.
- If another program uses port 80 or 443 (IIS, for example), stop it first; the installer stops with a pointer to
  `C:\Program Files\Caddy\data\caddy.log`.
- If the backend is not running, Caddy answers 502 until it starts.
- For access from outside the school later, add Tailscale and keep this setup for the school network.
