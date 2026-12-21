"""The dashboard. Start it with `league-analyst dashboard`."""

from collections.abc import Sequence
from pathlib import Path

import streamlit as st

from league_analyst.application.report import GameReport
from league_analyst.application.train import Knowledge
from league_analyst.domain.draft import Draft, Role, Side, TeamDraft
from league_analyst.domain.draft_report import DraftReport, evaluate_draft
from league_analyst.domain.review import Finding, Verdict
from league_analyst.infrastructure.media_server import MediaServer
from league_analyst.interface.player import HEIGHT, player_html
from league_analyst.interface.workspace import Workspace

WORKSPACE = Workspace()
LESSONS_PER_TEAM = 3


@st.cache_resource
def media_server() -> MediaServer:
    return MediaServer()


@st.cache_resource
def load_knowledge(version: float) -> Knowledge:
    """`version` is the file's date, so retraining is picked up without a restart."""
    return WORKSPACE.load_knowledge()


def review_page() -> None:
    names = WORKSPACE.report_names()
    if not names:
        st.title("Game review")
        st.info("No reviews yet. Analyse a VOD first, then reload this page:")
        st.code('league-analyst review vods/game.mp4 --teams "Blue team" "Red team"')
        return
    name = st.sidebar.selectbox("Game", names)
    try:
        report = WORKSPACE.report(name).load()
    except ValueError:
        st.error(f"{name} was reviewed with another version of LeagueAnalyst. Review it again.")
        return
    st.title(f"{report.draft.blue.team} vs {report.draft.red.team}")
    video = Path(report.video or "")
    if not video.is_file():
        st.warning(f"The video is no longer at {video}, so only the analysis is shown.")
    link = media_server().link(video) if video.is_file() else None
    st.iframe(player_html(report, link), height=HEIGHT)

    lessons, draft, table = st.tabs(["What to improve", "Draft", "All decisions"])
    with lessons:
        show_lessons(report)
    with draft:
        show_draft(report.draft)
    with table:
        show_findings(report)


def draft_page() -> None:
    st.title("Draft lab")
    path = WORKSPACE.knowledge_file
    if not path.is_file():
        st.info("Train the models first:")
        st.code("league-analyst fetch 2025 2026\nleague-analyst train")
        return
    knowledge = load_knowledge(path.stat().st_mtime)
    champions = sorted(knowledge.history.champions)
    teams = ["Unknown team", *sorted(knowledge.history.ratings)]
    chosen: dict[Side, TeamDraft] = {}
    for column, side in zip(st.columns(2), Side, strict=True):
        with column:
            team = st.selectbox(f"{side.title()} team", teams, key=f"{side}-team")
            picks = {
                role: st.selectbox(role.title(), champions, index=None, key=f"{side}-{role}")
                for role in Role
            }
        if all(picks.values()):
            chosen[side] = TeamDraft(team, {role: str(name) for role, name in picks.items()})
    if len(chosen) < len(Side):
        st.caption("Pick all ten champions to see who wins the draft.")
        return
    try:
        draft = Draft(chosen[Side.BLUE], chosen[Side.RED])
    except ValueError as error:
        st.error(str(error))
        return
    show_draft(evaluate_draft(draft, knowledge.history, knowledge.draft_model))


def show_draft(report: DraftReport) -> None:
    winner = report.draft_winner
    first, second, third = st.columns(3)
    first.metric("Draft winner", "Even" if winner is None else report.side(winner).team)
    second.metric("Win chance from the draft", f"{abs(report.blue_draft_edge):.1%}")
    third.metric("Past games behind this", report.evidence.title())
    st.caption(
        f"With team strength included, {report.blue.team} win "
        f"{report.blue_win_probability:.0%} of games like this. Half of all professional drafts "
        "are within 3 points of each other, and 95% are within 9."
    )
    for column, side in zip(st.columns(2), Side, strict=True):
        team = report.side(side)
        with column:
            st.subheader(f"{team.team} ({side})")
            st.markdown(f"**Synergy between the five:** {team.synergy_total:+.1%}")
            st.dataframe(
                [
                    {
                        "Role": s.role.title(),
                        "Champion": s.champion,
                        **edge(s.edge.value, s.edge.games),
                    }
                    for s in team.champions
                ],
                hide_index=True,
            )
            pairs = [*team.synergies[:2], team.synergies[-1]]
            st.dataframe(
                [
                    {
                        "Best and worst pairs": " + ".join(s.champions),
                        **edge(s.edge.value, s.edge.games),
                    }
                    for s in pairs
                ],
                hide_index=True,
            )
    st.subheader("Lane matchups")
    st.dataframe(
        [
            {
                "Role": s.role.title(),
                "Blue": s.blue,
                "Red": s.red,
                "Favours": s.favours.title() if s.favours else "Neither",
                **edge(abs(s.edge.value), s.edge.games),
            }
            for s in report.matchups
        ],
        hide_index=True,
    )
    st.caption(
        "The edge is the win rate above what these teams were expected to get. "
        "Few games together mean the edge is mostly unknown, so it stays close to zero."
    )


def edge(value: float, games: int) -> dict[str, str | int]:
    return {"Edge": f"{value:+.1%}", "Games": games}


def show_lessons(report: GameReport) -> None:
    for column, side in zip(st.columns(2), Side, strict=True):
        with column:
            st.subheader(report.draft.side(side).team)
            lessons = costliest(report.findings, side)
            if not lessons:
                st.write("No questionable decisions stood out.")
            for finding in lessons:
                st.markdown(f"**{clock(finding.clock)} · {finding.title}**")
                st.write(finding.reason)
                st.write(f"Better: {finding.advice}")


def costliest(findings: Sequence[Finding], side: Side) -> list[Finding]:
    """The questionable decisions that lost the most, leaving out repeats of the same moment."""
    chosen: list[Finding] = []
    for finding in sorted(findings, key=lambda f: f.swing):
        is_new = all(abs(finding.clock - other.clock) > 60 for other in chosen)
        if finding.side is side and finding.verdict is Verdict.QUESTIONABLE and is_new:
            chosen.append(finding)
    return chosen[:LESSONS_PER_TEAM]


def show_findings(report: GameReport) -> None:
    st.dataframe(
        [
            {
                "Time": clock(finding.clock),
                "Team": report.draft.side(finding.side).team,
                "Verdict": finding.verdict.title(),
                "What happened": finding.title,
                "Why": finding.reason,
                "Win chance": f"{finding.swing:+.0%}",
            }
            for finding in report.findings
        ],
        hide_index=True,
    )


def clock(seconds: int) -> str:
    return f"{seconds // 60:02}:{seconds % 60:02}"


def main() -> None:
    st.set_page_config(page_title="LeagueAnalyst", layout="wide")
    st.navigation(
        [
            st.Page(review_page, title="Game review", default=True),
            st.Page(draft_page, title="Draft lab"),
        ]
    ).run()


if __name__ == "__main__":
    main()
