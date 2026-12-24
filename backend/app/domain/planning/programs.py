"""What belongs to which kind of event, and what the three versions Simple, Classic and Full change."""

from dataclasses import dataclass, replace

from app.domain.planning.rules import Cover, EventKind, Seating, Style

MUSIC_DJ, MUSIC_BAND, MUSIC_SPEECH = "dj", "band", "speech"


@dataclass(frozen=True, slots=True)
class Program:
    seating: Seating
    chair: str
    cloths: bool = False
    dance: bool = False
    music: str = ""
    stage_faces_tables: bool = False  # the stage stands at the end of the tent, for speeches and shows
    lights: bool = False  # a frame of light strings over the party side
    lanterns: bool = False
    uplights: bool = False
    walls: int = 0  # closed sides of the tent
    high_tables: int = 0  # one for so many guests, 0 for none
    umbrellas: bool = False
    lounge: bool = False
    heaters: int = 0
    stools: bool = False
    ramp: bool = False


CLASSIC: dict[EventKind, Program] = {
    EventKind.GARDEN_WEDDING: Program(Seating.ROUND, "chair-chiavari", cloths=True, dance=True, music=MUSIC_DJ, lights=True, high_tables=30),
    EventKind.COMPANY_PICNIC: Program(Seating.LONG, "chair-folding", high_tables=30, umbrellas=True),
    EventKind.BACKYARD_BIRTHDAY: Program(Seating.LONG, "chair-resin", cloths=True, dance=True, lights=True, high_tables=20),
    EventKind.SCHOOL_FESTIVAL: Program(Seating.ROWS, "chair-folding", music=MUSIC_BAND, stage_faces_tables=True, high_tables=30, umbrellas=True),
    EventKind.CONFERENCE_LUNCH: Program(Seating.ROUND, "chair-resin", cloths=True, music=MUSIC_SPEECH, stage_faces_tables=True, high_tables=20),
    EventKind.EVENING_GALA: Program(
        Seating.ROUND,
        "chair-chiavari",
        cloths=True,
        dance=True,
        music=MUSIC_BAND,
        lights=True,
        lanterns=True,
        uplights=True,
        walls=1,
        high_tables=25,
        heaters=2,
    ),
}


def program_for(kind: EventKind, style: Style, cover: Cover, seating: Seating | None) -> Program:
    program = CLASSIC[kind]
    if style == Style.SIMPLE:
        music = MUSIC_DJ if program.dance and program.music == MUSIC_BAND else program.music
        program = replace(program, music=music, lights=False, lanterns=False, uplights=False, walls=0, high_tables=0, heaters=0)
    if style == Style.FULL:
        music = MUSIC_BAND if kind != EventKind.CONFERENCE_LUNCH else MUSIC_SPEECH
        program = replace(
            program, music=music, lights=True, lanterns=True, uplights=True, high_tables=max(program.high_tables - 10, 10), lounge=True,
            heaters=program.heaters * 2, stools=True, ramp=program.stage_faces_tables,
        )  # fmt: skip
    if cover == Cover.HALL:
        program = replace(program, lights=False, lanterns=False, walls=0, umbrellas=False, heaters=0)
    if cover == Cover.SKY:
        program = replace(program, lanterns=False, uplights=False, walls=0)
    if seating:
        # Not everybody can stand for a whole evening, so a standing party always gets a sofa corner.
        program = replace(program, seating=seating, lounge=program.lounge or seating == Seating.STANDING)
    return program
