# Mix Prep (free beta)

Mix Prep is an app for **Fender Studio Pro** on Windows (and, new and experimental, on the Mac) that listens to every track of a finished recording and
sets up the mix and the master for you: levels, pans, EQ, compression, reverb and delay, automation, VCAs and
the Main bus, all with Studio Pro's stock plug-ins. You then finish the mix by ear, usually on the VCA faders.

**[Download the latest Mix Prep and User Guide](https://github.com/billgoyette/Mix-Prep/releases/latest)** ·
**[Report a problem or send feedback](https://github.com/billgoyette/Mix-Prep/issues/new/choose)** ·
[Also on Google Drive](https://drive.google.com/drive/folders/1Fi4tDZ3SKTFxt5HuidXv2tyxun7fEHaR?usp=drive_link)

Mix Prep is free during the beta. Any beta version you download is yours to keep using for your own mixes, free
of charge, even after the beta ends. It runs offline and sends nothing anywhere.

## Why Mix Prep

As a physicist and electrical engineer, I've long thought that much of mixing is a mathematical problem. Break
each track's waveform down, see where the tracks collide in time and frequency, and you can work out a starting
point where every part has its own space: a clean mix with everything separated in time and frequency. That
separation is a standard principle of mixing, from Mike Senior's *Mixing Secrets for the Small Studio* back to
Dave Moulton's *Golden Ears* ear training. Mix Prep applies it to every track against every other one. It is an
a priori analysis tool: it measures your tracks and applies established mixing practice. There's no machine
learning, nothing is generated, and nothing is uploaded.

It isn't a black box that hands you a finished mix over the fence. Everything it applies is right there in your
song, on Studio Pro's own plug-ins, and the report explains each move and why, so you can see exactly what was
done and adjust it with your own ears. The math gets you a clean, balanced foundation; the feel and the final
balance are still yours. - Bill Goyette

## Finish the song first

Mix Prep starts where recording and editing end. It preps the mix and the master, and it does that well, but
it can't fix a performance or an arrangement. Before you run it, the song should be done:

- **Arrangement final:** every part you want is recorded; parts you don't want are deleted or muted.
- **Takes comped and edited:** the best take on each track, with timing and tuning fixed.
- **Clean-up done:** noise, hum, clicks, unwanted breaths and headphone bleed removed, gaps between phrases
  cleaned up, fades on clip edges.
- **Tempo and sections set:** the tempo map matches the recording, and Arranger sections (Verse, Chorus,
  Bridge...) are named.
- **No printed effects you don't want to keep:** Mix Prep adds its own EQ, compression, reverb and delay.

Muted tracks and clips are left out of the analysis, so spare takes can stay on the timeline.

## Ways to use it

| Use | What you give it | What you get |
| --- | --- | --- |
| Prep a Studio Pro mix | Your .song file (Mix Prep finds its Media folder) | A "(Mix Prep)" copy of the song with faders, pans, inserts, sends, FX channels, the Main bus chain, automation and VCAs set, plus the Mix Script report explaining every move |
| Stems only, or another DAW | A folder of stems | The Mix Script, Studio Pro presets and a Recall Sheet with every setting in console terms, to rebuild the mix in any DAW |
| Set the master | An export of your mixed song | The Main bus set for streaming loudness (-14, -16 or -11 LUFS) or a loud, finished release (-10.5 LUFS) |
| Fine Tune review | A bounce of your mix, and optionally its stems | A pro-style review, with the small final moves written to a "Fine Tune" copy of the song |
| Match a sound | A reference track, or stems of songs you like | The mix's tone aimed at the reference, or a learned style you can pick for any song |
| Check the arrangement | Your song, with Arrangement ideas on | Where parts crowd the same range and what to cut, thin or add, with an A/B copy |

A typical session: run Mix Prep on the song, open the (Mix Prep) copy, balance it by ear on the VCAs and
save. Then export it and use **Set master from an export** or **Fine Tune review**.

## Getting started

1. Download **MixPrep.exe** and the User Guide PDF from the
   [latest release](https://github.com/billgoyette/Mix-Prep/releases/latest). No installer: it runs as it is.
   The app isn't code-signed yet, so Windows may say "Windows protected your PC": click **More info**, then
   **Run anyway**.
   **On a Mac (experimental):** download **MixPrep-Mac.zip** instead, unzip it and move **MixPrep.app** to
   Applications. The first time, macOS blocks it because it isn't signed by Apple: open **System Settings >
   Privacy & Security**, scroll down and click **Open Anyway**.
2. Install the ready-made template: download **Mix-Prep-Template.zip** from the release, unzip it, and copy
   **MixPrep.songtemplate** and **MixPrep.data** into the **Templates** folder of your Studio Pro User Data
   folder (Studio Pro > Options > Locations > User Data shows where it is; on a Mac it's Settings, not Options). Restart Studio Pro: **MixPrep** is
   now in the New Song window's templates. It has every FX channel and the Main chain Mix Prep fills in, and one
   **SampleTrack** with Fat Channel, Compressor, Pro EQ and a Volume lane. (Prefer your own? Chapter 2 of the
   guide lists what a template needs.)
3. Start each song from the MixPrep template. Duplicate the SampleTrack once for each stem, so every track has
   the inserts, then put the finished tracks on them, name them after the stems, save and close the song.
4. In Mix Prep, pick the .song file, choose the Musical style, check the track list and click
   **Analyze and write script**. Then open "<your song> (Mix Prep).song" in Studio Pro. Your original song is
   never changed.

You need Fender Studio Pro and Windows 10 or 11, or a Mac with Apple silicon (M1 or newer). The Mac version is
new: everything works the same, but it has had less testing, so please report anything odd.

## Feedback and problem reports

Everything happens here on GitHub, so all the reports and ideas stay in one place where everyone can see
them. It needs a free GitHub account.

- **[Discussions](https://github.com/billgoyette/Mix-Prep/discussions):** questions, tips, mixes to share,
  and chat with other testers.
- **[Issues](https://github.com/billgoyette/Mix-Prep/issues/new/choose)**, with two forms:
  - **Problem report:** something broke, showed an error, or came out clearly wrong.
  - **Mix feedback or idea:** how a mix came out, what you changed by ear, what you wish it did.

Search the [open issues](https://github.com/billgoyette/Mix-Prep/issues) first: if yours is already there,
add a comment or a thumbs-up. Files over 25 MB (songs, stems) won't attach: share a Google Drive or Dropbox
link instead.

## Good to know

- **Your original song is safe.** Mix Prep always writes a separate "(Mix Prep)" copy and a "Mix Prep" folder
  of reports and presets next to your song.
- **Normalize tracks** and **Phrase leveling** are the only options that rewrite audio files. They keep the
  originals in Mix Prep\Originals, and **Restore originals** puts them back.
- **Native plug-ins only.** Mix Prep sets Studio Pro's own plug-ins; other plug-ins on your tracks are left as
  they are. Prefer your own? Dial the Recall Sheet's numbers into any third-party EQ, compressor or channel strip
  as a starting point, then refine by ear.
- **It's a starting point.** Expect to adjust by ear; the report explains each move.
- **Help menu:** in the app, it opens the User Guide, this page's problem and feedback forms, the latest
  download, and the license and notices.
- **PDFs for easy reading:** every release has the User Guide, the welcome page
  (Welcome-to-the-Mix-Prep-Beta.pdf), the license and the third-party notices as PDFs. The current ones are
  also in the [docs](docs) folder here, to read online.

## License

Any beta version you download is free to keep using for your own mixes, even after the beta ends. This page is for downloads and feedback; the source code
isn't published. See [LICENSE](LICENSE). It comes with no warranty, so keep backups of your songs. Mix Prep is an independent
tool and isn't affiliated with or endorsed by Fender or PreSonus. The open-source parts it includes are listed
in [THIRD-PARTY-NOTICES.txt](THIRD-PARTY-NOTICES.txt).
