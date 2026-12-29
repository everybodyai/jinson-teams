# Teams of experts for Jinson

[Jinson](https://jinson.everybodyai.dev) is an assistant for your desktop that you talk to. It can hand jobs to experts: AIs
with a job of their own that work together as a team. Here are teams to download, and the place to share yours.

## Our teams

| Team | Experts | What it does | What it needs |
| --- | --- | --- | --- |
| [Kitchen team](teams/kitchen) | 9 | Plans the week, keeps the stock and the shopping list, finds recipes and videos, and cooks along with you step by step | Python 3; the browser extension, for recipes and videos |
| [Ad takedown team](teams/ad-takedown) | 8 | Finds out which advertisers have your data, says what to switch off, and writes the mails that ask them to stop and to delete it. You send them yourself | Python 3; the browser extension, to look up whom to write to |
| [Software team](teams/software) | 5 | Makes small Python programs for the terminal: plans, writes, tests and reviews them, and gives you one file to run | Linux; Python 3, git and bubblewrap |
| [Studio team](teams/studio) | 12 | Makes desktop programs with windows, version after version. A version takes hours, and much of your AI plan | Linux; Python 3 with Qt, git and bubblewrap |

These four also come with Jinson: on the page **Experts**, choose **Ready-made teams**.

## Shared by others

None yet. Yours can be the first.

## Use a team

1. Download its `.jinson.zip`. Don't unpack it.
2. In Jinson, open **Experts**, choose **Export or import**, and pick the file.
3. Look at what the experts ask for, and at their helpers. Then approve what you agree with, and switch the team on.

> [!WARNING]
> **Look before you trust.** An expert's helpers are programs that run on your computer with your rights. A team arrives
> switched off, and no helper runs before you approve it. Read them first, also those of a team listed here: we look at
> each one, but we can miss something. Teams can get things wrong and do harm, and you use them at your own risk. See
> [Jinson's disclaimer](https://jinson.everybodyai.dev/disclaimer).

`python3 look.py <file>.jinson.zip` shows what is in a file without running or unpacking any of it.

## Share a team

**Before you share it**, export it from Jinson: **Experts**, then **Export or import**. Tick the team, and leave the history
out. Then run `python3 look.py` on the file, or import it again, and read it through: your name, your folders, keys and
anything private must not be in it. What you share here is public at once, and copies may stay even if it is removed later.

**Then hand it in:** [Share a team](https://github.com/everybodyai/jinson-teams/issues/new?template=share-a-team.yml) is a short form
where you drop the file. You need a free GitHub account.

If you know your way around GitHub, you can open a pull request instead. It adds a folder of its own under `submissions/`:

```
submissions/garden-team/
  garden-team.jinson.zip
  about.md                 what the team does, what it needs, and who made it
```

**What happens then.** We look at it, and may ask you something there. If we accept it, we move it to `teams/`
and add it to this page and to [Jinson's site](https://jinson.everybodyai.dev/#teams) by hand, so it takes a while. We don't
take a team that hides what it does, sends data where one wouldn't expect it, gets around Jinson's permissions, or is made to harm
or deceive people. We may also say no for other reasons.

**What you agree to.** You made the team yourself and copied it from nobody, and it is free for all: everybody may use, change
and share it for any purpose, without paying, asking or naming you. You make no claims for it. The whole of it, in short
sentences, is in [SHARING.md](SHARING.md); please read it before you share.

**Licenses.** Our four teams, and the rest of this repository, are under the [MIT License](LICENSE). Teams that others shared are
under [MIT No Attribution](LICENSE-SHARED).

**A problem with a team?** [Open an issue](https://github.com/everybodyai/jinson-teams/issues). If it is a security problem,
or something of yours should be taken down, write to [hello@everybodyai.dev](mailto:hello@everybodyai.dev) instead.
