# Teams of experts for Jinson

[Jinson](https://jinson.everybodyai.dev) is an assistant for your desktop that you talk to. It can hand jobs to experts: AIs
with a job of their own that work together as a team. Here are ours, as plain text, and the place to share yours.

## Our teams

| Team | Experts | What it does | What it needs | Download |
| --- | --- | --- | --- | --- |
| [Kitchen team](teams/kitchen) | 9 | Plans the week, keeps the stock and the shopping list, finds recipes and videos, and cooks along with you step by step | Python 3; the browser extension, for recipes and videos | [zip](https://github.com/everybodyai/jinson-teams/releases/download/teams/kitchen.jinson.zip) |
| [Ad takedown team](teams/ad-takedown) | 8 | Finds out which advertisers have your data, says what to switch off, and writes the mails that ask them to stop and to delete it. You send them yourself | Python 3; the browser extension, to look up whom to write to | [zip](https://github.com/everybodyai/jinson-teams/releases/download/teams/ad-takedown.jinson.zip) |
| [Software team](teams/software) | 5 | Makes small Python programs for the terminal: plans, writes, tests and reviews them, and gives you one file to run | Linux; Python 3, git and bubblewrap | [zip](https://github.com/everybodyai/jinson-teams/releases/download/teams/software.jinson.zip) |
| [Studio team](teams/studio) | 12 | Makes desktop programs with windows, version after version. A version takes hours, and much of your AI plan | Linux; Python 3 with Qt, git and bubblewrap | [zip](https://github.com/everybodyai/jinson-teams/releases/download/teams/studio.jinson.zip) |

These four also come with Jinson: on the page **Experts**, choose **Ready-made teams**.

## Shared by others

None yet. Yours can be the first.

## What a team is

Texts and small programs, all here to read. In a team's folder are:

```
teams/kitchen/
  README.md                who is in it, and what it needs
  jinson.toml              who is in it, what it is for, and how it makes its things
  experts/shopper/
    expert.md              what this expert does, in plain words
    expert.toml            its settings
    export.toml            what it asks to be allowed
    helpers/kitchen-book/  what only this expert has of a helper, such as what it may change
  helpers/kitchen-book/    a helper that several experts use: a program, with its README and tests
```

## Use a team

Our four are in Jinson already. For any other:

1. Read the team's folder, above all its helpers.
2. Download its zip from [the list above](#our-teams), or from [the release](https://github.com/everybodyai/jinson-teams/releases/tag/teams),
   which has one for every team here. It is made from the team's folder, anew whenever the folder changes.
3. In Jinson, open **Experts**, choose **Export or import**, and pick that file.
4. Look at what the experts ask for. Then approve what you agree with, and switch the team on.

You can also make the zip yourself, from a copy of this repository: `python3 team.py pack teams/<team>`. It needs Python 3.11 or
newer, and runs nothing of the team.

> [!WARNING]
> **Look before you trust.** An expert's helpers are programs that run on your computer with your rights. A team arrives
> switched off, and no helper runs before you approve it. Read them first, also those of a team listed here: we look at
> each one, but we can miss something. Teams can get things wrong and do harm, and you use them at your own risk. See
> [Jinson's disclaimer](https://jinson.everybodyai.dev/disclaimer).

## Share a team

Teams are shared as text, so that everybody can read them here. We don't take zip files; the zips to download are made from the text.

1. Export it from Jinson: **Experts**, then **Export or import**. Tick the team, and leave the history out.
2. Make a folder of text from it: `python3 team.py unpack <file>.jinson.zip submissions/<your-team>`
3. Read it through: your name, your folders, keys and anything private must not be in it. What you share here is public at
   once, and copies may stay even if it is removed later.
4. Say in its `README.md` what the team does, what it needs, and who made it, if you want to be named.
5. Hand it in, with a free GitHub account, in one of two ways:
   - **A pull request** that adds the folder. Without git: open [submissions](submissions), choose **Add file**, **Upload
     files**, and drag your folder there. GitHub makes the pull request for you.
   - **[The form](https://github.com/everybodyai/jinson-teams/issues/new?template=share-a-team.yml)**, if the folder is in a
     public repository of your own already: give us the link.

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
