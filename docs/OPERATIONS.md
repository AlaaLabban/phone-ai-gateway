# Operations

## Before you start

- **The bridge's service user must have uid 1000.** The containers run as `1000:1000` and share the spool folder with the bridge; if your user has another uid, change `user:` in `docker-compose.yml` to match.
- **The Arabic voice container asks for 8 CPUs** (`cpus: 8`). On a smaller machine lower it, or skip `phone-tts` entirely if you only need English.
- Set `SPOOL_DIR` in `brain.env` to the `spool/` folder of your checkout.

## First install, in order

1. `cp .env.example .env`, fill it in, then `scripts/render-config.sh` to write `config/pjsip.conf`.
2. `scripts/fetch-sounds.sh`, `scripts/fetch-models.sh`, and `scripts/fetch-lahgtna.sh` if you want Arabic replies.
3. `docker compose up -d --build`.
4. Point the adapter at `PBX_IP`, extension `100`, the SIP secret; tick **Account Active**.
5. On the host, install the Claude bridge:
   - copy `claude-brain/brain.env.example` to `/etc/phone-ai-gateway/brain.env` (mode 600) and fill it in;
   - log the **bridge's own** Claude config in once, as the service user: `CLAUDE_CONFIG_DIR=~/.claude-phone claude auth login`;
   - fill in `claude-brain/phone-claude.service`, copy it to `/etc/systemd/system/`, then `systemctl enable --now phone-claude`.
6. Dial `600` (echo test), then `2` and ask something.
7. Optional: Claude Code chats for digit 2 ([CLAUDE-CHATS.md](CLAUDE-CHATS.md)), the iPhone softphones ([channels/softphone.md](channels/softphone.md)) and the Telegram bot ([channels/telegram.md](channels/telegram.md)). [CALL-ME.md](CALL-ME.md) covers having the server phone you.

## Things worth knowing

- **Call counters and caps.** The bridge counts calls per day in `phone-usage.json` inside its config directory. `DAILY_CAP` is in `brain.env`.
- **Rollback.** Before changing a running service, copy its files aside (`cp -a phone-ai phone-ai.bak-YYYY-MM-DD`). Restore, `docker compose up -d --build phone-ai`, `systemctl restart phone-claude`. To retire the Arabic voice, `docker compose stop phone-tts`.
- **Updates.** The compose file marks every container `com.centurylinklabs.watchtower.enable=false`, so an image auto-updater leaves them alone. Update them deliberately.
- **Retention.** Recordings are deleted after processing; reply audio is swept after two hours.
- **Disk.** The images are about 1 GB and the models about 4 GB.
- **Call quality.** Every app call and ring-back logs one `RTCP` line (codec, loss, jitter, round-trip time) to `log/messages.log`: `grep RTCP log/messages.log`.
- **If answers stop.** Check, in this order: is `phone-claude` running (`systemctl status phone-claude`); does `claude auth status` (with the bridge's config directory) show the expected account; is the daily cap spent; do `docker logs phone-ai` and `docker logs phone-tts` show a failure.
- **Never set `ANTHROPIC_API_KEY`** in the bridge's environment. Claude Code would then bill the API instead of the subscription.
