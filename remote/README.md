# urPal phone remote

Use urPal from a phone, from anywhere: send tasks, follow them live, and approve or deny steps.

```
 phone page  <──encrypted──>  relay (Cloudflare)  <──encrypted──>  urPal on the PC
 (phone/)                     (relay/)                             (backend/remote.py)
```

## How it stays private

- **Pairing:** urPal shows a QR code in **Settings → Phone**. It links to the phone page, with a fresh 256-bit key after the `#`. Browsers never send the part after `#` to a server, so only the PC and that phone ever have the key.
- **End-to-end encryption:** every message is AES-256-GCM encrypted with that key before it leaves the PC or the phone. Each message is bound to its direction, and urPal ignores repeated or stale messages. The relay only passes along data it can't read or forge.
- **Rooms:** the relay joins a PC and a phone in a room named after a SHA-256 hash of the key. The relay never sees the key itself.
- **Notifications:** when the phone page is closed, the relay wakes the phone with Web Push. The text is encrypted by the PC with the pairing key, then wrapped again for the push service (RFC 8291), so neither the relay nor the push service can read it.
- **Keys on the PC:** stored in `%LOCALAPPDATA%\Jarvis\remote.json`, protected with Windows DPAPI, so only this Windows account can read them. Removing a phone in Settings deletes its key and tells the phone to forget it.
- **Screenshots:** a separate switch, off by default. When it's on, an approval card also carries a picture of the window in front, encrypted like everything else.

## Deploying the relay

urPal's relay runs at https://urpal-relay.urpal-app.workers.dev. It's a Cloudflare Worker with a Durable Object, and it fits Cloudflare's free plan. To run your own:

1. Install the tools: `npm i -g wrangler`, then run `wrangler login` with the Cloudflare account that will own the relay.
2. Create notification keys (once). Then store them, run from `remote/relay`:
   ```
   node -e "crypto.subtle.generateKey({name:'ECDSA',namedCurve:'P-256'},true,['sign']).then(async k=>{console.log('VAPID_PUBLIC='+Buffer.from(await crypto.subtle.exportKey('raw',k.publicKey)).toString('base64url'));console.log('VAPID_PRIVATE='+(await crypto.subtle.exportKey('jwk',k.privateKey)).d)})"
   wrangler secret put VAPID_PUBLIC
   wrangler secret put VAPID_PRIVATE
   ```
   Never commit the private key. If you lose it, make a new pair: phones just turn notifications on again.
3. Deploy, from `remote/relay`: `wrangler deploy`. It prints the relay's address, for example `https://urpal-relay.<you>.workers.dev`.
4. Set that address as `RELAY` in `backend/remote.py`. For testing, set the `URPAL_RELAY` environment variable instead.

## Testing locally

From `remote/relay`, put test keys in `.dev.vars` (never committed), then run `wrangler dev --local --port 8787`. Start urPal with `URPAL_RELAY=http://127.0.0.1:8787` and pair from Settings → Phone. The backend tests are in `backend/tests/test_remote.py`.
