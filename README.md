# My Steam Deck Gets Me — Steam Deck Dictation & Voice-to-Text for WoW Forever

[![Watch the video](https://github.com/user-attachments/assets/d87e2c3b-344e-45f0-a6fc-577fe8de57b1)](https://youtu.be/q2rwoR5S3Kg)


**Talk to your party without taking your hands off the Steam Deck.**

Open-source, offline **speech-to-text and push-to-talk dictation for Steam Deck**, designed for WoW Forever. Speak into the Deck’s built-in mic and turn your voice into in-game text chat, without using the on-screen keyboard. Your mic audio stays on your Deck.

The SteamOS companion and in-game addon support controller-friendly chat destination selection, word correction and message previews. Recognition is in English. This is a WoW Forever chat integration, not a system-wide voice keyboard.

[CurseForge listing](https://www.curseforge.com/wow/addons/my-steam-deck-gets-me) · [Watch the demonstration](https://youtu.be/q2rwoR5S3Kg)

[Install on your Steam Deck](#install) · [See the controls](#how-to-play) · [Compare test results](#test-results)

## Hold R4 and talk

Hold **R4**, say “Anyone up for Deadmines?”, and let go. Your words appear as text for your last chat destination.

![Holding R4 turns on the listening indicator, which shows who you’re talking to](docs/images/hold-r4.png)

## Pick who you’re talking to

Press **R4** twice and hold the second press to open the wheel. Aim with the right stick to pick Party, Guild, a friend, or another destination. Keep holding **R4** while you speak.

![The destination wheel shows chat channels and people you can select with the right stick](docs/images/destination-wheel.png)

## Fix a word with the D-pad

Press **Y** while a message is waiting. Use the **D-pad** to pick a word, then choose an alternative or remove it. Hold **R4** to say the word again.

![The correction panel shows how to select and change a word before sending](docs/images/correction.png)

## Send when you’re ready

Open **Options** on the wheel to send immediately, set a **2-, 3-, or 5-second countdown**, or choose **Wait for me** and press **A** when you’re ready. Press **B** to discard a message that’s waiting.

![The Options wheel shows countdown, manual send, and immediate send alongside the Commands menu](docs/images/send-options.png)

## How to play

| Gesture | What it does |
| --- | --- |
| **Hold R4**, speak, then release | Dictate to your last chat destination. The listening card shows where your message is going. |
| **Press R4 twice and hold the second press** | Open the destination wheel. Aim with the right stick to pick Say, Party, Guild, a whisper, or another destination. Keep holding R4 while you speak. |
| **Press Y** while a message is waiting | Open the correction menu. Use the D-pad to select a word and cycle through alternatives or remove it. Hold **R4** to say the word again. |
| **Press A** while a message is waiting | Send it now. Press **B** to discard it. R4 never sends. |
| **Hold R4 again** while a message is waiting | Keep talking: the new words are added to the waiting message. |

Open **Options** on the wheel to send immediately, wait for you to press send, or use a **2-, 3-, or 5-second countdown**. The default countdown is 2 seconds.

## Install

You’ll need a **Steam Deck running SteamOS**, **WoW Forever** (the Classic-based World of Warcraft client) set up through Battle.net as a non-Steam game with Proton, and about **2 GB of free space**. Dictation is in English. The tool was tested on a Steam Deck OLED and can be used in Game Mode or Desktop Mode.

Switch to **Desktop Mode**, open **Konsole**, and run:

```bash
git clone https://github.com/yerenutku/my-steam-deck-gets-me.git ~/my-steam-deck-gets-me && bash ~/my-steam-deck-gets-me/install.sh
```

The installer sets up the SteamOS companion and the in-game addon. It also offers to configure Steam Input so the right stick can aim at the wheel without turning the camera. Once you enter the world, hold **R4** and say something. [Full installation guide](docs/install.md)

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

Recognition uses an English speech model on the Deck’s GPU and a word list to help with WoW terms such as **Deadmines** and **Ironforge**. You can add your friends’ and guildmates’ names to `service/names.txt`.

Speech recognition runs locally. The tool keeps audio and transcripts for up to 200 recent dictations in `service/history/` on your Deck. You can delete those files any time.

## Credits and license

Built by a WoW player together with Claude (Anthropic). The project code is [MIT licensed](LICENSE).

- Speech recognition uses NVIDIA Parakeet unified-en 0.6B (CC BY 4.0), the [GGUF build by handy-computer](https://huggingface.co/handy-computer/parakeet-unified-en-0-6b-gguf), and [transcribe.cpp](https://pypi.org/project/transcribe-cpp/) on Vulkan.
- Pause detection uses Silero VAD (MIT) through sherpa-onnx (Apache 2.0).
- The Deck’s button positions in the controller data come from [Decktation](https://github.com/silverfoxy/decktation) (MIT). The common-word list uses OpenAI Whisper’s tokenizer (MIT).

Created independently of Blizzard Entertainment and Valve.
