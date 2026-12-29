# Why people pick a clipping tool — and where the market leaves money on the table

This document is the evidence base for every product and pricing decision in Clip Theory.
It exists so that when we argue about a feature, we argue from what buyers actually reward.

## 1. The category and who is in it

"Long video in, vertical clip out" is a mature category. The main players, grouped by how they
actually compete:

**Cloud clipping suites** — OpusClip, Klap, Vizard, 2short.ai, Submagic, Riverside's Magic Clips.
The pitch is "paste a YouTube link, get ten clips." They own the mindshare and they set the
expectations users bring to us.

**Editing suites with auto-reframe** — CapCut (desktop + mobile), Descript, Premiere's auto-reframe,
DaVinci Resolve's smart reframe. These are not clip generators, they are editors that happen to
solve the vertical problem. They win on control and lose on speed.

**Local / privacy-first tools** — mostly open-source projects (auto-editor, ffmpeg wrappers) and a
handful of indie Mac apps. Small, unpolished, but they own the "my footage never leaves my machine"
objection, which matters more every year.

**Agencies doing it by hand** — the real competitor for a lot of spend. A freelancer charging
$5–15 per clip is the benchmark price our software is measured against.

## 2. What makes the leaders desirable

The desirability is not one thing. It is a stack of five promises, and the leaders are good at
three or four of them.

**Speed.** The single biggest driver. OpusClip's whole funnel is built on "10 clips in 60 seconds."
Users tolerate a lot of mediocrity for a result in under two minutes. Any tool that makes someone
wait on a render queue starts the relationship in debt.

**Caption quality.** Captions are not a feature, they are the product for most users. Word-by-word
highlighted captions in a bold, legible style are what makes a clip look "professional" on a phone
screen with the sound off. Submagic and CapCut's caption presets are the reason people pay them.
A clip with no captions is, to a modern viewer, an unfinished clip.

**Trust in the selection.** The promise is "we find the good part." Users cannot verify this cheaply,
so they judge it by feel: does the first clip look like a moment a human would have picked? When it
doesn't, the tool feels like a slot machine and people churn. This is why "AI picks your best
moments" is simultaneously the most valuable and the most fragile claim in the category.

**Brand consistency.** Anyone posting weekly has a look — a font, a colour, a caption style. Tools
that let you save that look and apply it in one click turn a one-off purchase into a habit.
CapCut templates and Submagic brand kits both monetise this.

**No-friction publishing.** The last mile is where people give up. Downloading a file, opening
TikTok, re-uploading, re-typing the caption — that's four chances to abandon. Every platform that
shortens that path (CapCut's share sheet, OpusClip's direct scheduling) is rewarded for it.

## 3. Where the leaders are weak

These weaknesses are our openings. Each one maps to a decision in our build.

**Per-minute pricing punishes success.** Most cloud tools meter on source minutes. The user's
incentive is to upload less, which is the opposite of the habit we want. A flat price with
unlimited minutes is a genuine differentiator, and it is only possible because we do no cloud
compute.

**Upload is a cost and a liability.** Every cloud clip requires the footage to leave the machine.
That is a real objection for anyone working with client material, unreleased product, or anything
under NDA — and it is a real bill for us (storage + egress + GPU minutes). Local-first processing
deletes both the objection and the cost.

**Free tiers are deliberately crippled in insulting ways.** Watermarks that cover the subject,
exports capped at 480p, three-day credit expiry. Users notice, and it poisons the funnel. A free
tier that is *limited* (a few exports a month) but *not degraded* converts better and generates
less resentment.

**The "virality score" is opaque.** OpusClip shows a number out of 100 with no explanation. When
the user disagrees — and they often do — they have nothing to argue with, so they stop trusting the
tool entirely. An explainable score ("this window is loud and dense with speech, 34s long, which is
the sweet spot for retention") survives disagreement, because the user can see the reasoning and
overrule it.

**Reframe is face-only.** Auto-reframe that only tracks faces fails on hands, products, gameplay,
pets, and anything where the subject isn't a face. Motion-based tracking is a cheap, robust
complement.

**No affordable programmatic access.** The API tiers of the cloud tools start in the hundreds per
month, which locks out the indie developer and the small agency. A local CLI/API on the desktop
build is nearly free for us to offer and is a real reason to buy Studio.

## 4. What this means for Clip Theory

| Market expectation | How we match it | How we beat it |
| --- | --- | --- |
| Fast results | In-browser export, no upload, no queue | Nothing to upload means nothing to wait for |
| Great captions | Four caption styles, word-level highlight, SRT/VTT import | Captions are editable per word, and brand colours apply to them |
| Trustworthy selection | Audio-energy scoring | Every score comes with its reasons, and you can accept or ignore them |
| Brand consistency | Saved recipes | Recipes are local, unlimited on paid, and include brand colours |
| Easy publishing | Share sheet + deep links | Native share on mobile via Capacitor, six platforms in one pass |
| Predictable price | Flat monthly | Unlimited minutes, no credit expiry, a real lifetime option |
| Privacy | — | Footage never leaves the device. This is structural, not a policy |
| Cheap API | — | Local API/CLI on the desktop build |

## 5. The three-platform argument

The same codebase ships three ways, and each one earns its place:

- **Web** is the acquisition surface. Zero install, works on any laptop, and because the processing
  is all client-side our marginal cost per user is a static file fetch. This is the version that
  can be free to try without us losing money on it.
- **Desktop** (Tauri 2) is the power surface. A real window, a real file picker, no browser sandbox
  limits, and the natural home for the local CLI/API, watch folders and native FFmpeg.
- **Mobile** (Capacitor 6) is the publishing surface. The share sheet is the point: export a clip
  and hand it straight to TikTok, Instagram or Facebook without a download-and-reupload round trip.

## 6. Sources and how to keep this current

The competitor claims above are the standard, widely-repeated positioning of each product
(per-minute metering, credit systems, watermark policies, API pricing tiers). They move — pricing
pages change quarterly. Before a pricing change ships, re-check:

- OpusClip and Submagic pricing pages (the two we are most directly compared to)
- CapCut's desktop feature set (it is the free default and it keeps absorbing features)
- Stripe's published fee schedule (see `MONETIZATION.md` — our discount floor is derived from it)

If a competitor closes one of our gaps, the answer is not to match them feature-for-feature. It is
to go deeper on the two things they structurally cannot copy: local processing and an explainable
score.
