# My Steam Deck Gets Me — Steam Deck Dictation & Voice-to-Text for WoW Forever

[![Watch the video](https://github.com/user-attachments/assets/d87e2c3b-344e-45f0-a6fc-577fe8de57b1)](https://youtu.be/q2rwoR5S3Kg)


**Talk to your party without taking your hands off the Steam Deck or the Steam Controller.**

Free, open-source, offline **voice-to-text for WoW Forever on the Steam Deck**, and on a Steam Machine or any SteamOS computer with the Steam Controller. Hold a button, speak into the Deck’s built-in mic or any microphone your system uses (a headset, for example), and your words appear in chat. No on-screen keyboard. Your audio stays on your device. English only.

[Install](#install) · [Controls](#controls) · [Test results](#test-results) · [CurseForge](https://www.curseforge.com/wow/addons/my-steam-deck-gets-me) · [Video](https://youtu.be/q2rwoR5S3Kg)

## Hold R4 and talk

Say “Anyone up for Deadmines?” and let go. It goes to your last chat.

![Holding R4 turns on the listening indicator, which shows who you’re talking to](docs/images/hold-r4.png)

## Pick who you’re talking to

Press **R4** twice and aim with the right stick. Friends, whispers and recent people are under **Players**.

![The wheel: Say, Party, Guild, Players, Yell, Commands, World Chats and Options](docs/images/destination-wheel.png)

## Fix a word

Press **Y** while a message is waiting. Pick another word with the D-pad, or hold **R4** and say it again.

![The correction panel shows how to select and change a word before sending](docs/images/correction.png)

## Send it your way

Send at once, after a countdown, or when you press **A**. **Commands** has quick actions and emotes.

![Two wheels: when to send, and the quick commands](docs/images/send-options.png)

## Controls

| Button | What it does |
| --- | --- |
| **Hold R4** | Talk. Hold it again to add to a waiting message. |
| **R4 twice** | Open the wheel. **R4** or **B** closes it. |
| **A** / **B** / **Y** | Send / drop / correct a waiting message. |

Rather use **L4**, **L5** or **R5**? On the wheel: **Options › Talk button**.

The Steam Controller (2026) has the same back buttons, with the same names, and works the same way: wired, over Bluetooth or through its wireless puck.

## Install

You need a **Steam Deck with SteamOS** (or a **Steam Machine** or other SteamOS computer with a **Steam Controller** and a microphone), **WoW Forever** (through Battle.net, as a non-Steam game with Proton) and **2 GB of free space**.

1. Switch to **Desktop Mode** and download **[the installer](https://github.com/yerenutku/my-steam-deck-gets-me/releases/latest/download/Install-My-Steam-Deck-Gets-Me.desktop)**.
2. Double-click it and choose **Continue**. A window does the rest, the addon included.
3. Start WoW, hold **R4** and say something.

The app starts by itself in Game Mode and Desktop Mode, and keeps itself up to date. [Full guide](docs/install.md)

Prefer the terminal?

```bash
git clone https://github.com/yerenutku/my-steam-deck-gets-me.git ~/my-steam-deck-gets-me && bash ~/my-steam-deck-gets-me/install.sh
```

## Test results

We tested six speech models and five engines across **93 WoW chat recordings** from one player using the built-in mic on a Steam Deck OLED. We compared Decktation’s model and engine, and Voxpression twice: as the complete app (version 2.2.2, three passes, no player names learned) and as its Whisper model alone.

| Transcription setup | 51 lab lines | 28 fresh lines | 14 in-game dictations |
| --- | ---: | ---: | ---: |
| **My Steam Deck Gets Me**, given the player’s names | **14.2%** | **9.4%** | **5.2%** |
| My Steam Deck Gets Me as a fresh install (no player names) | 16.6% | 9.4% | 6.2% |
| Decktation’s model and engine (tested 21 Nov 2026) | 20.8% | 14.9% | 6.2% |
| Voxpression app 2.2.2, no player names learned (mean of 3 passes; tested 11–12 Dec 2026) | 28.7% | 12.4% | 5.2% |
| Whisper base.en alone (the model in Voxpression 2.2.2; tested 21 Nov 2026) | 33.5% | 20.3% | 15.5% |

The table shows **word error rate**. Lower is better. We tuned on the lab lines and saved the fresh lines for a separate check. On those 28 fresh lines, our setup had **37% lower word error rate** than Decktation’s setup. Against the Voxpression app, the fair pair is the two fresh installs, where neither knows any player names: ours was ahead on the fresh lines (9.4% against 12.4%) and one word behind on the 14 in-game dictations (6.2% against 5.2%). Our first row knows the player’s names, as the tool does in play once it has read your friends, guild, group, quests and bags from the game (in this test the list was given by hand). Voxpression learns player names over time too; that was not measured.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/charts/accuracy-dark.png">
  <img alt="Word error rates for the tested transcription setups across the three sets" src="docs/charts/accuracy-light.png">
</picture>

**What made the difference?** The names correction step helps with player names and WoW terms. With the same Parakeet setup, it brought the fresh-set error rate from **13.4% to 9.4%**. Running Parakeet on the Deck’s GPU took about **0.3 seconds of compute per line**, compared with about **1.3 seconds** for Decktation’s CPU setup. In live use, text appeared about **one second after releasing R4**.

### Speed and in-game frame rate

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/charts/speed-dark.png">
  <img alt="Compute time and fresh-set word error rate for ten transcription setups" src="docs/charts/speed-light.png">
</picture>

Qwen3-ASR was more accurate on the fresh set (**7.4%** word error rate). It took about **3–5 seconds** per line with WoW running, which is why we shipped the faster Parakeet setup.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/charts/fps-dark.png">
  <img alt="WoW frame rates at idle and during transcription with different setups" src="docs/charts/fps-light.png">
</picture>

In our uncapped in-game test, WoW ran at **52–58 FPS** during Parakeet transcription. The slowest frame took **37 ms**.

[Full lab report](docs/lab-report.md) · [Run the tests yourself](docs/run-the-tests.md)

## Recognition and privacy

Everything runs on your Deck or Steam Machine. The addon reads names from your game (friends, guild, quests, bags) so they are spelled right. You can add your own to `service/names.txt`.

The last 200 dictations, with audio, are kept in `service/history/` on your device. Delete them any time.

## Credits and license

Built by a WoW player together with Claude (Anthropic). The project code is [MIT licensed](LICENSE).

- Speech recognition uses NVIDIA Parakeet unified-en 0.6B (CC BY 4.0), the [GGUF build by handy-computer](https://huggingface.co/handy-computer/parakeet-unified-en-0-6b-gguf), and [transcribe.cpp](https://pypi.org/project/transcribe-cpp/) on Vulkan.
- Pause detection uses Silero VAD (MIT) through sherpa-onnx (Apache 2.0).
- The Deck’s button positions in the controller data come from [Decktation](https://github.com/silverfoxy/decktation) (MIT), the Steam Controller’s from [steam-controller-dsu](https://github.com/njanke96/steam-controller-dsu) (MIT). The common-word list uses OpenAI Whisper’s tokenizer (MIT).

Created independently of Blizzard Entertainment and Valve.
