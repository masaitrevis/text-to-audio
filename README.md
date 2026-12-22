# NextBotics Book Studio

Turn a book into a full narration, a timed two-voice reading or an AI conversation. Review the script, render an episode, then cut captioned vertical videos from the same recording.

The [original browser reader](index.html) still works independently. The studio needs a running Python and FFmpeg backend. Opening its HTML directly or using GitHub Pages alone will not run the renderer.

## Start locally

Install Docker with Compose, then run these commands from a terminal.

```sh
git clone https://github.com/masaitrevis/text-to-audio.git
cd text-to-audio
docker compose up --build
```

Open [localhost:8080](http://127.0.0.1:8080). No API key is required for the built-in English voices, reading mode, local artwork or video exports.

For a quick test, open **Or paste text**, select **Try a sample passage** and click **Prepare script**. Review it, select **Include YouTube video** and record. Once the player appears, choose a start time and length under **Social clips**. Download the files under **Exports**.

## Make a 60-minute podcast

1. Select a book you have permission to adapt. Use a text-based PDF, EPUB, DOCX, Markdown or UTF-8 text file. The upload limit is 100 MB and the extracted text limit is 6 million characters. Scan-only PDFs need OCR first. Check column order, tables, footers and headers manually.
2. Pick **Reading room** for two voices reading selected passages across the book. Choose **AI discussion** for hosts discussing the material in their own words. **Audiobook** reads your reviewed script at its natural length.
3. Choose 60 minutes, two different voices and a cover style. Preview the voices. AI discussions process long books in sections, condense the notes and write the episode in segments. Generation time and cost grow with book size. Start with a short chapter and a one-minute target.
4. Review every line for accuracy, omissions and pronunciation. A podcast script uses one turn per line beginning with `A:` or `B:`. You can also replace the draft with your own two-host script.
5. Record. For a one-hour episode the plan aims for roughly 9,300 words. The renderer measures actual speech and adjusts tempo. If a substantial rewrite is needed it suggests a revised word count. It does not loop the source to fill an hour. MP3 encoder delay can add a fraction of a second.
6. Play the audio, choose a suggested turn or mark the current player position. Adjust the start and length and export as many 3–90 second videos as you like. Suggestions are spaced speech boundaries, not AI rankings. Review the first and last words and approximate captions before posting.

## Choose the opening

**Skip preface and other front matter** is on by default for new imports. The studio looks for English front matter followed by a recognizable first chapter, part, book, prologue or introduction before passage selection or AI scripting. Unclear openings remain available for review. Turn it off before import to keep the preface. Check the first lines of the draft, especially in PDFs. In an audiobook draft, put the cursor before the first word and select **Start at cursor** to trim the opening manually.

The reader skips punctuation-only lines, decorative breaks and explicit page labels. It keeps sentence punctuation for phrasing, along with decimals and abbreviations. The uploaded file stays intact. Existing audio is unchanged. To apply automatic opening detection to older projects, re-import the source.

## Self-hosted neural voices

Run these commands from the repository root. The setup script checks model hashes in the sibling directory `../voice-models`. The voice service runs on CPU on an internal Docker network.

~~~sh
sh voices/setup.sh
docker compose -f compose.yaml -f compose.neural.yaml up -d --build
~~~

On a VPS, append `-f compose.neural.yaml` after `-f compose.vps.yaml` in the existing Compose command. Keep both files in subsequent updates. Heart and Michael are the default pair with neural speech enabled. Try **Storytelling** for a slower audiobook, **Conversational** for dialogue or **Energetic** for a faster pace. Use **Record a new voice take** to record an edited script or a new cast in a separate project. It reuses available cover art and leaves prior recordings and clips intact.

## Prepare files for publishing

Pick the voice for each host. The portrait next to each voice shows the presenter for that seat. The same character is used in animated episodes, portrait clips and the illustrated thumbnail. Select **Illustrated presenters** under **Cover design** to use the cast on the square artwork too, without an API key. For older recordings, re-render with the same script to update the video without generating new speech. The original MP4 stays under **All files and captions** as an **.original.mp4** file.

Open **Episode downloads** for Spotify audio, the widescreen MP4 or a YouTube thumbnail. **Create clip** builds a file on the server. **Download clip** saves it on your device. For [Spotify Clips](https://support.spotify.com/uk/creators/article/clips/) choose 15–90 seconds. The studio also supports shorter clips for Shorts. [Verify your YouTube channel](https://support.google.com/youtube/answer/71673) before uploading episodes longer than 15 minutes.

Both renderers output progressive H.264 High Profile at 25 fps with Rec.709, fast start and stereo AAC-LC at 48 kHz. The original illustration and waveform layouts are scaled to HD during encoding. The **Checked** label reports a local file inspection including stream count, duration, codec, dimensions and audio format. A platform still evaluates uploads and content independently. Keep each episode below 12 hours and 256 GB. Review the [Spotify video guidelines](https://support.spotify.com/us/creators/article/publishing-videos/) before release.

## Output files

| File | Contents |
| --- | --- |
| episode.mp3 | Mono 48 kHz, 128 kbps audio for manual upload to Spotify for Creators |
| episode-hosts.mp4 or episode.mp4 | Optional 1920 × 1080 MP4 with animated presenters or cover and waveform, with captions |
| thumbnail.jpg | Illustrated 1280 × 720 YouTube thumbnail |
| clip-*.mp4 | 1080 × 1920 portrait videos for Shorts, Reels and TikTok |
| cover.png | Square 1600 × 1600 episode art |
| script.txt, timeline.json, *.srt | Script, speech timing and estimated captions |

There is no automatic publishing. Choose **Animated presenters** or **Cover & waveform** independently for the widescreen episode and vertical clips. Both styles retain captions. Widescreen discussions show both hosts, portrait cuts follow the current speaker, and full narrations feature a single host. AI artwork is optional. The animated option uses original illustrated hosts selected by voice with audio-driven mouth shapes, blinks and nods. This is stylised animation, with no face upload or external avatar service. Review rights and disclose synthetic speech before publishing. See [Spotify audio uploads](https://support.spotify.com/us/creators/article/publishing-audio-episodes/) and [YouTube encoding guidance](https://support.google.com/youtube/answer/1722171).

## Optional AI and voice services

For Compose, copy `.env.example` to `.env` and set only the values you want. Recreate the service after changes with `docker compose up -d`. For native Python, set environment variables in the shell before launch.

| Feature | Setup | Data sent |
| --- | --- | --- |
| Local discussion | Run [Ollama](https://ollama.com/) and set `OLLAMA_MODEL` to the exact installed name from `ollama list`. The default is `qwen3:8b`. | Book sections and notes to your Ollama server |
| Neural voices | Run [Kokoro FastAPI](https://github.com/remsky/Kokoro-FastAPI) and set `KOKORO_URL` to its base URL without /v1. Additional English presets appear. | Selected spoken lines to that server |
| Cloud discussion | Set `OPENAI_API_KEY` and choose OpenAI. Override `OPENAI_TEXT_MODEL` if needed. | Book sections, notes and title to the [OpenAI API](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create) |
| AI cover | Set the same API key and select AI cover. Override `OPENAI_IMAGE_MODEL` if needed. | Title and art direction to the [Image API](https://developers.openai.com/api/docs/guides/image-generation) |

OpenAI API usage is separately billed. Keep keys on the server. For Docker Desktop, the example addresses use host.docker.internal. A service bound only to loopback may be unreachable from a container. Use the native launch below if your models run on the same computer and need loopback access. No public model endpoint is needed.

## Private discussion writer

Use the optional **compose.writer.yaml** overlay with the VPS or local Compose configuration. It adds an internal CPU-only Ollama service with one model, no public port and a 2500 MB memory limit. The model is loaded on demand. Review generated scripts for unsupported details and the requested duration before recording. The speech service and writer operate independently.

Populate the named volume once before enabling the overlay. The temporary downloader has no access to recordings.

~~~sh
docker volume create nextbotics-book-studio_writer
docker run --rm -v nextbotics-book-studio_writer:/root/.ollama -e OLLAMA_HOST=127.0.0.1:11434 --entrypoint /bin/sh ollama/ollama@sha256:d77166071334b4e4f1047054cbf9492e444b2d34dcd4b4dea571ef3aeeed896d -c 'ollama serve >/tmp/server.log 2>&1 & sleep 3; ollama pull qwen3:1.7b'
~~~

For the VPS, append **-f compose.writer.yaml** to the existing list of Compose files and retain the original project name. To upgrade saved files once, run **python -m studio.upgrade** in a separate container using the same recordings volume and user. It renders in a temporary folder, backs up previous videos, and replaces them only after local validation. Files that already passed the current checks are skipped. Run one migration at a time.

## Storage and operation

- The default configuration is single-user and local. Keep the port on loopback. Only the dedicated VPS configuration enables owner sign-in. Do not expose the local port.
- Docker saves books, drafts, generated media and speech caches in the recordings volume. Native Python uses the projects directory or `STUDIO_DATA`. These are private working files and should stay out of version control.
- Run one worker. The queue handles one job at a time. Keep the server running. After a restart, open **My projects** and retry interrupted work. Completed speech chunks and AI notes are reused. A video interrupted mid-encode starts again. Stopping a job can wait for an in-progress model request.
- Allow storage for WAV chunks, roughly 170 MB per hour of raw speech, plus exports. Long video renders can take considerable CPU time. Export audio first if resources are limited.
- Editing and re-recording a script replaces old exports after confirmation. Download any versions you want to keep. Deleting a project removes its local files.

## Native setup and tests

Use Python 3.12, FFmpeg with flite, libass, libx264, libmp3lame and AAC, ffprobe and DejaVu Sans fonts. Debian packages are ffmpeg and fonts-dejavu-core.

```sh
python -m venv .venv
# On Windows PowerShell use .venv\Scripts\Activate.ps1
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn studio.app:app --host 127.0.0.1 --port 8080
```

```sh
python -m unittest discover -s tests -v
# Optional long test on a generated book
TEST_HOUR=1 python -m unittest discover -s tests -v
# Optional browser test with the studio already running
python -m pip install playwright
python -m playwright install chromium
python tests/browser.py
```

The offline tests render real audio and both video sizes and probe the resulting streams. Provider tests use mock responses and spend no API credits.

## Private VPS mode

Use compose.vps.yaml as the base behind an HTTPS reverse proxy. Do not combine it with the local Compose file. Set STUDIO_HOST to the bare DNS hostname, attach the proxy to a dedicated Docker network called nextbotics_book_studio and forward requests to nextbotics-book-studio:8080 preserving the Host header. Limit request bodies to 105 MB. No application port is published.

Keep the checkout in a private parent directory. Before starting, put a random 24-byte or longer URL-safe setup secret in ../activation outside the checkout. The container user (UID 10001) needs read access. Keep this value private. The first sign-in requires the code and a new owner password of 12 or more characters. Once the password is set the setup code cannot grant access again. Sign in with only your password on other devices. Sessions expire after seven days or on restart. Use one worker and one replica.

Keep the recordings volume backed up. It also holds the password verifier. The single-owner deployment limits CPU and memory, so long episodes may take time. Model endpoints and cloud keys are optional and must be connected explicitly. Never put credentials in the repository.
