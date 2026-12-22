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
2. Pick **Reading room** for two voices reading selected passages across the book. Choose **AI discussion** for hosts discussing the material in their own words. **Audiobook** reads the entire extracted text at its natural length.
3. Choose 60 minutes, two different voices and a cover style. Preview the voices. AI discussions process long books in sections, condense the notes and write the episode in segments. Generation time and cost grow with book size. Start with a short chapter and a one-minute target.
4. Review every line for accuracy, omissions and pronunciation. A podcast script uses one turn per line beginning with `A:` or `B:`. You can also replace the draft with your own two-host script.
5. Record. For a one-hour episode the plan aims for roughly 9,300 words. The renderer measures actual speech and adjusts tempo. If a substantial rewrite is needed it suggests a revised word count. It does not loop the source to fill an hour. MP3 encoder delay can add a fraction of a second.
6. Play the audio, choose a suggested turn or mark the current player position. Adjust the start and length and export as many 3–90 second videos as you like. Suggestions are spaced speech boundaries, not AI rankings. Review the first and last words and approximate captions before posting.

## Output files

| File | Contents |
| --- | --- |
| episode.mp3 | Mono 48 kHz, 128 kbps audio for manual upload to Spotify for Creators |
| episode.mp4 | Optional 1280 × 720 H.264 video with AAC stereo, cover art, audio waveform and captions |
| clip-*.mp4 | 1080 × 1920 portrait videos for Shorts, Reels and TikTok |
| cover.png | Square 1600 × 1600 episode art |
| script.txt, timeline.json, *.srt | Script, speech timing and estimated captions |

There is no automatic publishing. Videos use the cover as a visual backdrop with a moving waveform and captions. AI artwork is optional. The app does not create video avatars. Review rights and disclose synthetic speech before publishing. See [Spotify audio uploads](https://support.spotify.com/us/creators/article/publishing-audio-episodes/) and [YouTube encoding guidance](https://support.google.com/youtube/answer/1722171).

## Optional AI and voice services

For Compose, copy `.env.example` to `.env` and set only the values you want. Recreate the service after changes with `docker compose up -d`. For native Python, set environment variables in the shell before launch.

| Feature | Setup | Data sent |
| --- | --- | --- |
| Local discussion | Run [Ollama](https://ollama.com/) and set `OLLAMA_MODEL` to the exact installed name from `ollama list`. The default is `qwen3:8b`. | Book sections and notes to your Ollama server |
| Neural voices | Run [Kokoro FastAPI](https://github.com/remsky/Kokoro-FastAPI) and set `KOKORO_URL` to its base URL without /v1. Six additional English presets appear. | Selected spoken lines to that server |
| Cloud discussion | Set `OPENAI_API_KEY` and choose OpenAI. Override `OPENAI_TEXT_MODEL` if needed. | Book sections, notes and title to the [OpenAI API](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create) |
| AI cover | Set the same API key and select AI cover. Override `OPENAI_IMAGE_MODEL` if needed. | Title and art direction to the [Image API](https://developers.openai.com/api/docs/guides/image-generation) |

OpenAI API usage is separately billed. Keep keys on the server. For Docker Desktop, the example addresses use host.docker.internal. A service bound only to loopback may be unreachable from a container. Use the native launch below if your models run on the same computer and need loopback access. No public model endpoint is needed.

## Storage and operation

- This is a single-user, local application. Keep the port on loopback. No login, multi-user isolation or public upload protection is provided.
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
