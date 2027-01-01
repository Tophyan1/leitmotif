"""What the pages receive. Dates are ISO strings (UTC days), and a period's last day is included."""

from typing import Literal

from pydantic import BaseModel

from leitmotif.discovery import Age
from leitmotif.periods import PeriodKind
from leitmotif.records import RecordKind

Unit = Literal["day", "month", "year"]


class PeriodInfo(BaseModel):
    id: str
    label: str
    kind: PeriodKind
    first: str
    last: str
    description: str
    previous: str | None  # IDs of the periods before and after
    next: str | None


class EraInfo(BaseModel):
    id: str
    label: str
    first: str
    last: str


class Between(BaseModel):
    id: str
    first: str
    last: str


class EraSet(BaseModel):
    label: str
    eras: list[EraInfo]
    between: list[Between]  # the periods with music that are in no era


class Bar(BaseModel):
    start: str
    hours: float
    plays: int
    period: str | None  # the ID of the bar's own period
    since: str | None  # the first and last day it is about, if that isn't the whole month or year
    until: str | None


class MissingDetails(BaseModel):
    """What hasn't been fetched from Spotify yet, so covers, pictures or genres are missing."""

    songs: int
    all_songs: bool
    artists: int


class History(BaseModel):
    """What there is to choose from."""

    first: str
    last: str
    months: list[Bar]  # from the start of regular listening
    era_sets: list[EraSet]
    missing: MissingDetails
    demo: bool  # an invented history


class Numbers(BaseModel):
    hours: float
    plays: int
    songs: int
    artists: int
    days: int
    minutes_per_day: int  # on days with music
    busiest_day: str
    busiest_minutes: int
    streak_days: int
    streak_start: str


class Comparison(BaseModel):
    label: str
    change: float  # of the hours: 0.5 is 50 % more
    per_day: bool  # for eras, which differ in length
    shortened: bool  # with only as many days as there are of this period


class Credit(BaseModel):
    """An artist of a song. `page` says whether there is a page to link to."""

    name: str
    page: bool


class Song(BaseModel):
    name: str
    artist: str  # the one its album is filed under
    credits: list[Credit]  # everybody; its plays count for each of them
    uri: str
    plays: int
    cover: str | None


class Artist(BaseModel):
    name: str
    hours: float
    picture: str | None


class Obsession(Song):
    """A song's best days: as many as the kind of obsession has, from `first` to `last`, with its plays then."""

    first: str
    last: str
    burst: float  # weighted plays
    share: float  # of all weighted listening in those days


class PlaylistLink(BaseModel):
    id: str
    song_count: int


class EraStory(BaseModel):
    """What an era's page has besides the statistics of any period."""

    set_label: str
    number: int  # its place among the `count` eras of the set
    count: int
    story: str  # its description, or a sentence from the data
    covers: list[str]
    defining: list[Song]
    obsessions: list[Obsession]
    playlist: PlaylistLink | None  # the one made for it


class MonthTop(BaseModel):
    """A month's most played song, and the artist you listened to longest; both null without music."""

    period: str  # the ID of the month
    start: str
    song: Song | None
    artist: Artist | None
    bar: Bar


class YearStory(BaseModel):
    """What a year's page has besides the statistics of any period."""

    months: list[MonthTop]  # as far as there is any history
    defining: list[Song]


class EraCard(BaseModel):
    id: str
    label: str
    first: str
    last: str  # at most the last day of the history
    hours: float
    per_week: float  # hours, over the days of the era that the history covers
    covers: list[str]


class SharedSong(Song):
    """`plays` is of both eras together."""

    plays_earlier: int
    plays_later: int


class EraPair(BaseModel):
    """Two eras by their place in the set, and what they have in common."""

    earlier: int
    later: int
    like: float  # from 0 to 1
    shared: int  # songs played in both
    songs: list[SharedSong]  # those played most in both


class EraCards(BaseModel):
    label: str
    eras: list[EraCard]
    pairs: list[EraPair]


class Stay(BaseModel):
    """Days outside your usual country, and what you played then."""

    countries: list[str]  # two-letter codes, most played in first
    first: str
    last: str
    period: str
    minutes: int  # of music
    songs: list[Song]


class Places(BaseModel):
    first: str  # of the history
    last: str
    stays: list[Stay]


class Eras(BaseModel):
    period: PeriodInfo
    sets: list[EraCards]


class Replaced(BaseModel):
    old: Song
    new: Song


class Check(BaseModel):
    """What an update would have changed on Spotify when it was `checked` (UTC). When `outdated`, the playlist should
    have other songs by now."""

    checked: str
    outdated: bool
    gone: bool  # the playlist isn't in the account any more
    added: list[Song]
    removed: list[Song]  # those not in the history have 0 plays
    replaced: list[Replaced]  # by another release of the same song
    reordered: bool
    public: bool  # made public by Spotify when the website made it, and not known to be private since


class Made(BaseModel):
    id: str


class PlaylistCard(BaseModel):
    """A playlist and what it should have now. With a `problem`, that isn't known. One that isn't `made` yet has an ID
    that says what it would be made from."""

    id: str
    made: bool
    deals: bool  # has a random hand of songs, and can be given new ones
    name: str
    about: str
    song_count: int
    covers: list[str]
    problem: str | None
    era: str | None = None  # the ID of the era it was made for
    first: str | None = None  # and its dates
    last: str | None = None
    check: Check | None = None  # the last one, if any


class PlaylistCards(BaseModel):
    label: str
    playlists: list[PlaylistCard]


class Playlists(BaseModel):
    period: PeriodInfo
    sets: list[PlaylistCards]


class PlaylistPage(BaseModel):
    period: PeriodInfo
    playlist: PlaylistCard
    songs: list[Song]  # in the playlist's order
    version: str  # changes with the songs
    must_ask: bool  # before it is made, Spotify has to say which songs it can play
    left_out: list[Song]  # that Spotify couldn't play when last asked


class FadingSong(Song):
    """An obsession with its plays in the best week, and in each 30 days of the year after."""

    months: list[int]
    fate: Literal["burnt", "faded", "stayed"]


class Fading(BaseModel):
    """What became of the obsessions that began in the period, those played most in months 7 to 12 first."""

    faded_from: int  # plays in months 7 to 12
    stayed_from: int
    middle: list[float]  # the best week and each month after: the median of all obsessions, as a share of the best week
    recent: int  # obsessions without a full year after them yet
    songs: list[FadingSong]


class Timeline(BaseModel):
    """`first` and `last` are the days the chart runs from and to."""

    period: PeriodInfo
    first: str
    last: str
    week: list[Obsession]  # each song's best 7 days
    quarter: list[Obsession]  # its best 90 days, versions counted together
    fading: Fading | None  # null if no obsession of a week in the period has a full year after it


class SongRow(Song):
    hours: float
    first: str  # play in the period, as `last`
    last: str
    over_time: list[int] = []  # only in lists: the plays from each of their `times`
    new: bool = False  # only in lists: whether you first played it in their period
    age: Age | None = None  # when you first played it, ever; null if its release date isn't known


class ArtistRow(Artist):
    plays: int
    songs: int
    first: str
    last: str
    over_time: list[int] = []


class Songs(BaseModel):
    period: PeriodInfo
    artist: str | None  # if the list is only of their songs
    rows: list[SongRow]  # most played first
    unit: Unit
    times: list[str]  # the start of each day, month or year (`unit`) in the period


class Artists(BaseModel):
    period: PeriodInfo
    rows: list[ArtistRow]  # most time first
    unit: Unit
    times: list[str]


class Found(BaseModel):
    """Search results: the best matches, and how many there are."""

    artists: list[ArtistRow]
    songs: list[SongRow]
    artist_count: int
    song_count: int


class EraShare(BaseModel):
    id: str
    label: str
    share: float  # of the listening time in that era


class EraShares(BaseModel):
    label: str
    eras: list[EraShare]


class Inside(BaseModel):
    """A song or artist in the chosen period."""

    plays: int
    hours: float
    rank: int


class Profile(BaseModel):
    """The whole history with a song or an artist."""

    rank: int  # songs by plays, artists by time
    count: int  # of all songs or artists
    plays: int
    hours: float
    first: str
    last: str
    best_first: str  # the best 90 days
    best_last: str
    best_plays: int
    months: list[Bar]
    clock: list[int]  # plays per hour of the day in local time; empty if no country is known
    era_sets: list[EraShares]
    inside: Inside | None  # null for all time, or if not played in the period


class Milestone(BaseModel):
    plays: int
    date: str
    days: int  # since the first play


class SongPage(BaseModel):
    period: PeriodInfo
    song: SongRow
    skip_share: float  # of all plays, short ones included
    milestones: list[Milestone]
    profile: Profile


class ArtistPage(BaseModel):
    period: PeriodInfo
    artist: Artist
    songs: list[SongRow]  # the most played ones
    song_count: int
    profile: Profile


class Part(BaseModel):
    """What one column of a trend shows; null if there were too few plays."""

    start: str
    last: str
    period: str  # the ID of the period
    values: list[float | None] | None
    counts: list[int] | None = None  # only for skips: the plays each value is about, also of a missing one


class Trend(BaseModel):
    """Shares, over the chosen period and per quarter of the whole history. `values` and `now` go with `names`."""

    names: list[str]
    now: list[float | None] | None  # null without plays
    parts: list[Part]


class YearHours(BaseModel):
    year: int
    plays: list[int]  # per hour of the day, local time


class Session(BaseModel):
    period: str  # the ID of the day, or days, it was on
    start: str
    minutes: int
    plays: int
    artist: str  # listened to longest
    picture: str | None


class SessionYear(BaseModel):
    year: int
    sessions: int
    typical: int  # minutes: the median
    long: int  # one in ten was longer


class Sessions(BaseModel):
    count: int
    typical: int
    long: int
    longest: list[Session]
    years: list[SessionYear]


class Habits(BaseModel):
    period: PeriodInfo
    cover: str | None  # of the most played song, for the page's colour
    week: list[list[int]] | None  # null without plays or a known country
    years: list[YearHours]
    devices: Trend
    starts: Trend
    skips: Trend  # not parts of a whole: the share skipped of all plays, with shuffle on, and with shuffle off
    sessions: Sessions


class Genre(BaseModel):
    name: str
    also: list[str]  # genres with nearly the same listening
    hours: float
    artists: list[Artist]  # the ones you listened to longest
    artist_count: int


class GenreYears(BaseModel):
    """The share of each genre (rows) in each year (columns)."""

    years: list[int]
    names: list[str]
    also: list[list[str]]  # per name: genres with nearly the same listening
    shares: list[list[float]]


class Genres(BaseModel):
    known: float | None  # the share of the listening time with artists whose genre is known; null without plays
    top: list[Genre]
    years: GenreYears


class VarietyYear(BaseModel):
    year: int
    top_ten: float | None  # null, as `artists`, below 1,000 plays
    artists: float | None


class Variety(BaseModel):
    """`top_ten` is the share of plays of the ten most played artists, `artists` how many 1,000 random plays have."""

    top_ten: float | None
    artists: float | None
    years: list[VarietyYear]


class NewPart(BaseModel):
    """A quarter. `new` is null if there were too few plays, `kept` also while it's too early to say."""

    start: str
    last: str
    period: str
    new: float | None
    discovered: int
    kept: float | None


class NewSongs(BaseModel):
    since: str  # from when they count: at first every song looks new
    new: float | None  # null if nothing in the period counts
    discovered: int
    kept: float | None
    parts: list[NewPart]


class Decade(BaseModel):
    name: str
    plays: int
    share: float


class Place(Artist):
    """One of the top artists of a year, by time."""

    year: int
    rank: int
    share: float  # of the year's listening time


class Comeback(Song):
    """A song that returned after more than a year. `plays` is how often you played it since."""

    left: str  # the day of the last play before the silence
    back: str
    days: int
    picked: bool  # whether you chose it yourself when it returned


class Comebacks(BaseModel):
    """Those that returned in the chosen period, longest silence first. The history is from `first` to `last`."""

    first: str
    last: str
    songs: list[Comeback]


class Layers(BaseModel):
    """Every quarter split by the year you first played each song. The first year stands for all before it too."""

    years: list[int]
    parts: list[Part]  # with a share per year
    songs: list[list[Song]]  # per year, those you played most lately
    since: str  # from when that is


class Taste(BaseModel):
    period: PeriodInfo
    cover: str | None  # of the most played song, for the page's colour
    genres: Genres
    variety: Variety
    new: NewSongs | None  # null without a year of regular listening
    reigns: list[Place]  # the top artists of every year, in order
    reign_places: int  # how many there are of a year, at most
    comebacks: Comebacks | None  # null if there are none in the whole history
    layers: Layers | None  # null without at least two years to tell apart, or a quarter with enough plays
    ages: Trend
    decades: list[Decade]  # of the plays with a known release date
    dated: float | None  # the share of plays that is; null without plays


FigureUnit = Literal["hours", "minutes", "number", "share"]


class Side(BaseModel):
    """One of two compared periods, and the days that count: fewer than it has if the other one is unfinished."""

    label: str
    first: str
    last: str


class Figure(BaseModel):
    """`one` is of the chosen period. `change` is a part of `other` (0.5 is 50 % more), or for shares the difference."""

    name: str
    unit: FigureUnit
    one: float | None
    other: float | None
    change: float | None
    total: bool = False  # of the whole period, also when the others are per 30 days


class Mover(BaseModel):
    """A song with its plays, or an artist with their hours."""

    name: str
    artist: str | None  # of a song, as `uri` and `credits`
    credits: list[Credit]
    uri: str | None
    picture: str | None
    one: float
    other: float


class Movers(BaseModel):
    more: list[Mover]  # in the chosen period than in the other
    less: list[Mover]


class Compare(BaseModel):
    """Everything from `sides` on is empty without another period, or without music in one of them."""

    period: PeriodInfo
    cover: str | None  # of the most played song, for the page's colour
    other: PeriodInfo | None
    sides: list[Side] | None  # the chosen one and the other
    per_month: bool  # amounts are the average per 30 days, as the periods differ in length
    figures: list[Figure]
    artists: Movers | None
    songs: Movers | None


class RecordCard(BaseModel):
    """`value` is as in `records.Record`."""

    kind: RecordKind
    value: int
    first: str
    last: str
    period: str  # the ID of the days it happened
    whole_month: bool  # those days are a month, or as much of it as there is
    song: Song | None
    artist: str | None
    picture: str | None
    equalled: int
    next: "RecordCard | None" = None  # the next best one, unless it was equalled


class Records(BaseModel):
    period: PeriodInfo
    cover: str | None
    records: list[RecordCard]


class DayPlay(Song):
    """One play. `plays` is how often the song was played that day."""

    at: str  # local time, "08:14"
    minutes: float
    skipped: bool


class DaySession(BaseModel):
    """A listening session, as far as it was on this day. Times are local."""

    start: str
    end: str
    began: str | None  # when it began, if that was the day before
    ended: str | None  # when it ended, if that was the day after
    minutes: int  # of music
    silence: int | None  # minutes since the session before
    device: str
    shuffled: bool
    plays: list[DayPlay]


class DayStory(BaseModel):
    """What a single day's page has."""

    offset: int | None  # minutes that the clocks were ahead of UTC; null if the times are in UTC
    sessions: list[DaySession]


class DayCalendar(BaseModel):
    first: str
    minutes: list[int]  # of music, for every day from `first`
    steps: list[int]  # four values that split the days with music into fifths


class WeekOfYear(BaseModel):
    label: str  # the year, or both if the week crosses New Year: "2025/26"
    period: str
    minutes: int  # of music
    song: Song | None  # the most played one


class ThisWeek(BaseModel):
    """The week it is now, in earlier years."""

    first: str
    last: str
    years: list[WeekOfYear]


class FilmWeek(BaseModel):
    start: str  # a Monday
    minutes: int  # of music
    songs: list[int]  # places in the film's `songs`: the most played in the four weeks up to its end


class Film(BaseModel):
    """Every week of the period; no weeks if the history has none of it."""

    period: PeriodInfo
    first: str
    last: str
    songs: list[Song]  # with their plays in the whole history
    weeks: list[FilmWeek]
    covers: int  # how many songs a week has at most


class Question(BaseModel):
    """Songs with different covers that you played a lot in one month, and far more in its year than in any other."""

    year: int
    period: str  # the ID of the month
    songs: list[Song]


class Guess(BaseModel):
    period: PeriodInfo
    years: list[int]  # to choose from
    questions: list[Question]


class NewSong(Song):
    age: Age | None


class FirstPlayed(BaseModel):
    """Songs you had never played before the period, also in the first year of listening, when most are."""

    count: int
    songs: list[NewSong]  # the most played ones in it


class Overview(BaseModel):
    """`numbers` is null if there was no music in the period; the rest is empty then."""

    period: PeriodInfo
    numbers: Numbers | None
    comparison: Comparison | None
    unit: Unit
    bars: list[Bar]
    week: list[list[int]] | None  # plays per weekday, from Monday, and hour in local time
    songs: list[Song]
    artists: list[Artist]
    first_played: FirstPlayed | None = None  # null if there are none, for all time and for single days
    era: EraStory | None = None  # only for eras
    year: YearStory | None = None  # only for years
    day: DayStory | None = None  # only for single days
    calendar: DayCalendar | None = None  # only for all time
    this_week: ThisWeek | None = None  # only for all time
    months: list[MonthTop] = []  # only for all time, from the start of regular listening
