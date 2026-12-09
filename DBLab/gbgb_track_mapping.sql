/* =====================================================================================
   GBGB track name mapping
   -------------------------------------------------------------------------------------
   Purpose
     Maps every track name found in the scraped gbgb.org.uk JSON archive
     (E:\UK GH FILES\gbgb.org.uk Files) to one stable TrackId. Use it when loading
     meetings so that renamed tracks keep one continuous history.

   Tables
     dbo.GBGB_Track         one row per track (venue / operation), TrackId is the key
     dbo.GBGB_TrackNameMap  one row per source spelling -> TrackId (the lookup table)

   How to use when loading
     Match on UPPER(LTRIM(RTRIM(<name>))) against GBGB_TrackNameMap.SourceName.
     Prefer the JSON field  meetings[].trackName  over the track part of the file name
     (see "File name vs JSON" below). Any name that does not match is a NEW track or
     spelling: stop and add a row here rather than loading it unmapped.

   Archive coverage when this was built (scan of all MeetingPages files, 2026-12-07)
     First meeting folder 2014-01-06, last 2026-12-06. 4,656 meeting-day folders.
     A first date of 2014-01-06..11 means "present when the archive starts", not the
     track's opening date. A last date of 2026-12-04..06 means "still racing at the
     end of the archive".
     The 67 days that have a DatePages file but no MeetingPages folder are all days
     with no racing at all (DatePages count = 0): 1-5 Jan 2014, every Christmas Day,
     1 Mar 2018 (snow), 24 Mar - 17 May 2020 (COVID shutdown).

   File name vs JSON
     Meeting files are named  <date>.<TRACK>.<meetingId>.json. The track part of the
     file name is NOT always the same as the JSON trackName:
       - 525 Star Pelaw meetings (mid-Dec 2024 onward) are in files named
         PELAW GRANGE, but their JSON trackName is "Star Pelaw".
       - 1 Hove meeting (2024-07-25) is in a file named BRIGHTON & HOVE, but its
         JSON trackName is "Hove".
     Both spellings are mapped below so either source can be used, but JSON is the
     reliable one.

   Mapping decisions
     - Renames of the SAME venue share one TrackId:
         Sittingbourne -> Central Park, Mildenhall -> Suffolk Downs,
         The Valley -> Valley, Pelaw Grange -> Star Pelaw, Brighton & Hove -> Hove.
     - Perry Barr -> Dunstall Park was a RELOCATION to a newly built track at
       Wolverhampton Racecourse, not a rename. They have separate TrackIds, linked by
       PredecessorTrackId / SuccessorTrackId. Run times are not comparable.
     - Mildenhall (closed Jan 2018) and Suffolk Downs (opened Jan 2022) are the same
       stadium, but there was a 4-year gap and the track was redeveloped. Check that
       times and track records are comparable before mixing the two periods.
     - Towcester has one TrackId even though it did not race from Aug 2018 to May 2020.

   Sources (opened 2026-12-07)
     Dunstall Park / Perry Barr move:
       https://en.wikipedia.org/wiki/Dunstall_Park_Greyhound_Stadium
       https://www.dunstallpark-greyhounds.co.uk/news/racing/perry-barr-is-on-the-move-a-new-chapter-begins-at-dunstall-park
     Pelaw Grange -> Star Pelaw:
       https://en.wikipedia.org/wiki/Pelaw_Grange
       https://greyhoundnewsuk.com/article/star-sports-celebrate-1st-anniversary-of-buying-pelaw-grange
     Mildenhall / Suffolk Downs:
       https://en.wikipedia.org/wiki/Mildenhall_Stadium
       https://sisracing.tv/suffolk-off-through-august-but-greyhound-infrastructure-intact
     Valley:            https://en.wikipedia.org/wiki/Valley_Greyhound_Stadium
     Swindon:           https://racingpost.com/news/britain/phased-closure-of-swindons-abbey-stadium-announced-bringing-more-than-73-years-of-greyhound-racing-at-the-track-to-an-end-a2pbQ9j72EEn
                        https://swindonlink.com/sport-and-leisure/greyhounds-last-race/
     Oxford & Suffolk Downs 2026:
       https://www.racingpost.com/greyhounds/big-blow-for-greyhound-racing-as-sis-cancels-contracts-at-oxford-and-suffolk-downs-a6AY51v5riSm/
       https://greyhoundnewsuk.com/article/oxford-and-suffolk-downs-set-to-cease-racing-at-the-end-of-the-week
     Belle Vue:         https://en.wikipedia.org/wiki/Belle_Vue_Stadium
     Crayford:          https://en.wikipedia.org/wiki/Crayford_Stadium
     Henlow:            https://en.wikipedia.org/wiki/Henlow_Stadium
     Central Park:      https://en.wikipedia.org/wiki/Central_Park_Stadium
     Peterborough:      https://en.wikipedia.org/wiki/Peterborough_Greyhound_Stadium
     Poole:             https://en.wikipedia.org/wiki/Poole_Stadium
     Shawfield:         https://en.wikipedia.org/wiki/Shawfield_Stadium
     Towcester:         https://en.wikipedia.org/wiki/Towcester_Greyhound_Stadium
     Coventry (2014):   https://en.wikipedia.org/wiki/2014_UK_%26_Ireland_Greyhound_Racing_Year
     Town names for venues that were not looked up are general knowledge.

   Written for SQL Server 2012 or later (no DROP ... IF EXISTS).
   ===================================================================================== */

SET NOCOUNT ON;

IF OBJECT_ID('dbo.GBGB_TrackNameMap', 'U') IS NOT NULL DROP TABLE dbo.GBGB_TrackNameMap;
IF OBJECT_ID('dbo.GBGB_Track', 'U')        IS NOT NULL DROP TABLE dbo.GBGB_Track;

CREATE TABLE dbo.GBGB_Track (
    TrackId             int           NOT NULL CONSTRAINT PK_GBGB_Track PRIMARY KEY,
    TrackName           nvarchar(50)  NOT NULL CONSTRAINT UQ_GBGB_Track_Name UNIQUE,  -- latest name used in JSON
    Town                nvarchar(50)  NULL,
    Status              varchar(10)   NOT NULL CONSTRAINT CK_GBGB_Track_Status CHECK (Status IN ('Open','Closed')),
    FirstMeetingInData  date          NOT NULL,   -- earliest meeting under any of its names
    LastMeetingInData   date          NOT NULL,   -- latest meeting under any of its names
    PredecessorTrackId  int           NULL,       -- operation moved here from this track
    SuccessorTrackId    int           NULL,       -- operation moved from here to this track
    Notes               nvarchar(400) NULL
);

CREATE TABLE dbo.GBGB_TrackNameMap (
    SourceName          nvarchar(50)  NOT NULL CONSTRAINT PK_GBGB_TrackNameMap PRIMARY KEY, -- UPPER-case, trimmed
    TrackId             int           NOT NULL CONSTRAINT FK_GBGB_TrackNameMap_Track REFERENCES dbo.GBGB_Track (TrackId),
    AppearsIn           varchar(12)   NOT NULL CONSTRAINT CK_GBGB_TrackNameMap_AppearsIn CHECK (AppearsIn IN ('JSON+File','JSON only','File only')),
    JsonFirstMeeting    date          NULL,       -- first / last meeting with this JSON trackName
    JsonLastMeeting     date          NULL,
    JsonMeetings        int           NOT NULL,   -- meetings with this JSON trackName
    FileMeetings        int           NOT NULL,   -- meeting files with this name in the file name
    NameStatus          varchar(10)   NOT NULL CONSTRAINT CK_GBGB_TrackNameMap_Status CHECK (NameStatus IN ('Current','Former','Variant')),
    Notes               nvarchar(400) NULL
);

/* -------------------------------------------------------------------------------------
   Tracks. Dates are from the JSON trackName scan. Ordered by TrackId (alphabetical by
   the latest name).
   ------------------------------------------------------------------------------------- */
INSERT INTO dbo.GBGB_Track (TrackId, TrackName, Town, Status, FirstMeetingInData, LastMeetingInData, PredecessorTrackId, SuccessorTrackId, Notes) VALUES
 ( 1, N'Belle Vue',     N'Manchester',          'Closed', '2014-01-08', '2020-06-09', NULL, NULL, N'Last public race 6 Jun 2020 (data has 9 Jun). ARC confirmed closure Aug 2020 after COVID.'),
 ( 2, N'Central Park',  N'Sittingbourne',       'Open',   '2014-01-09', '2026-12-05', NULL, NULL, N'Known as Sittingbourne in GBGB data until 26 Jun 2016, then Central Park from 25 Jun 2016 (one-day overlap).'),
 ( 3, N'Coventry',      N'Coventry',            'Closed', '2014-01-07', '2014-02-22', NULL, NULL, N'Brandon Stadium. Racing stopped suddenly when the owner pulled out, Feb 2014.'),
 ( 4, N'Crayford',      N'Crayford',            'Closed', '2014-01-07', '2025-01-19', NULL, NULL, N'Entain closed it. Final meeting Sun 19 Jan 2025.'),
 ( 5, N'Doncaster',     N'Doncaster',           'Open',   '2014-01-10', '2026-12-06', NULL, NULL, NULL),
 ( 6, N'Dunstall Park', N'Wolverhampton',       'Open',   '2025-08-27', '2026-12-05', 16,   NULL, N'New track inside Wolverhampton Racecourse that replaced Perry Barr. Data starts with trials 27 Aug 2025. First race 8 Sep 2025 behind closed doors, first public meeting 19 Sep 2025.'),
 ( 7, N'Hall Green',    N'Birmingham',          'Closed', '2014-01-06', '2017-07-29', NULL, NULL, N'Closed Jul 2017.'),
 ( 8, N'Harlow',        N'Harlow',              'Open',   '2014-01-10', '2026-12-04', NULL, NULL, NULL),
 ( 9, N'Henlow',        N'Henlow',              'Closed', '2014-01-09', '2024-01-21', NULL, NULL, N'Lease not renewed, site going to housing. Last meeting Sun 21 Jan 2024.'),
 (10, N'Hove',          N'Brighton & Hove',     'Open',   '2014-01-08', '2026-12-06', NULL, NULL, N'One file named BRIGHTON & HOVE (2024-07-25). Its JSON trackName is Hove.'),
 (11, N'Kinsley',       N'Kinsley',             'Open',   '2014-01-07', '2026-12-06', NULL, NULL, NULL),
 (12, N'Monmore',       N'Wolverhampton',       'Open',   '2014-01-06', '2026-12-05', NULL, NULL, N'Monmore Green. Not the same track as Dunstall Park.'),
 (13, N'Newcastle',     N'Newcastle upon Tyne', 'Open',   '2014-01-07', '2026-12-05', NULL, NULL, NULL),
 (14, N'Nottingham',    N'Nottingham',          'Open',   '2014-01-06', '2026-12-04', NULL, NULL, NULL),
 (15, N'Oxford',        N'Oxford',              'Closed', '2022-08-16', '2026-04-03', NULL, NULL, N'Reopened Aug 2022 (closed 2012). Stopped racing Apr 2026 when SIS cancelled its media contract. No meetings 4 Apr - 6 Dec 2026. Reports of a restart are unconfirmed, so re-check.'),
 (16, N'Perry Barr',    N'Birmingham',          'Closed', '2014-01-07', '2025-08-23', NULL, 6,    N'Final meeting Sat 23 Aug 2025. ARC moved the operation to Dunstall Park.'),
 (17, N'Peterborough',  N'Peterborough',        'Closed', '2014-01-08', '2020-03-21', NULL, NULL, N'Did not reopen after the COVID shutdown. Permanent closure announced 20 May 2020.'),
 (18, N'Poole',         N'Poole',               'Closed', '2014-01-11', '2020-03-22', NULL, NULL, N'No racing after the COVID shutdown. Greyhound closure announced 22 Sep 2020.'),
 (19, N'Romford',       N'Romford',             'Open',   '2014-01-06', '2026-12-05', NULL, NULL, NULL),
 (20, N'Shawfield',     N'Glasgow',             'Closed', '2014-01-10', '2020-03-14', NULL, NULL, N'Did not return after the COVID shutdown, Mar 2020.'),
 (21, N'Sheffield',     N'Sheffield',           'Open',   '2014-01-06', '2026-12-06', NULL, NULL, NULL),
 (22, N'Star Pelaw',    N'Chester-le-Street',   'Open',   '2014-01-10', '2026-12-05', NULL, NULL, N'Pelaw Grange until 15 Dec 2024. Bought by Star Sports and renamed Star Pelaw from 14 Dec 2024. File names still say PELAW GRANGE.'),
 (23, N'Suffolk Downs', N'Mildenhall',          'Closed', '2014-01-07', '2026-04-02', NULL, NULL, N'Was Mildenhall until it closed 12 Jan 2018. Reopened as Suffolk Downs (data from 12 Jan 2022, first meeting 8 Feb 2022). No racing Jul 2024 - late 2025 after a fire. Stopped Apr 2026 when SIS cancelled its contract.'),
 (24, N'Sunderland',    N'Sunderland',          'Open',   '2014-01-07', '2026-12-06', NULL, NULL, NULL),
 (25, N'Swindon',       N'Swindon',             'Closed', '2014-01-06', '2025-12-27', NULL, NULL, N'Abbey Stadium. Last public meeting 23 Dec 2025, final behind-closed-doors meeting 27 Dec 2025.'),
 (26, N'Towcester',     N'Towcester',           'Open',   '2014-12-06', '2026-12-06', NULL, NULL, N'Opened 6 Dec 2014. Went into administration Aug 2018, no racing until it reopened 22 May 2020.'),
 (27, N'Valley',        N'Ystrad Mynach',       'Open',   '2023-08-22', '2026-12-06', NULL, NULL, N'Formerly an independent track. Pre-licence trials ran as THE VALLEY (7 meetings, 22 Aug - 3 Nov 2023). GBGB racing from 3 Nov 2023. The only track in Wales.'),
 (28, N'Wimbledon',     N'London',              'Closed', '2014-01-10', '2017-03-25', NULL, NULL, N'Closed Mar 2017.'),
 (29, N'Yarmouth',      N'Great Yarmouth',      'Open',   '2014-01-06', '2026-12-06', NULL, NULL, NULL);

/* -------------------------------------------------------------------------------------
   Source spellings -> TrackId.
   JsonMeetings / FileMeetings are counts of meeting files across the whole archive.
   They match for every name except PELAW GRANGE, STAR PELAW, HOVE and BRIGHTON & HOVE
   (see "File name vs JSON" above).
   ------------------------------------------------------------------------------------- */
INSERT INTO dbo.GBGB_TrackNameMap (SourceName, TrackId, AppearsIn, JsonFirstMeeting, JsonLastMeeting, JsonMeetings, FileMeetings, NameStatus, Notes) VALUES
 (N'BELLE VUE',       1, 'JSON+File', '2014-01-08', '2020-06-09', 1914, 1914, 'Former',  N'Track closed.'),
 (N'SITTINGBOURNE',   2, 'JSON+File', '2014-01-09', '2016-06-26',  608,  608, 'Former',  N'Renamed Central Park, Jun 2016.'),
 (N'CENTRAL PARK',    2, 'JSON+File', '2016-06-25', '2026-12-05', 4966, 4966, 'Current', NULL),
 (N'COVENTRY',        3, 'JSON+File', '2014-01-07', '2014-02-22',   20,   20, 'Former',  N'Track closed.'),
 (N'CRAYFORD',        4, 'JSON+File', '2014-01-07', '2025-01-19', 5841, 5841, 'Former',  N'Track closed.'),
 (N'DONCASTER',       5, 'JSON+File', '2014-01-10', '2026-12-06', 4146, 4146, 'Current', NULL),
 (N'DUNSTALL PARK',   6, 'JSON+File', '2025-08-27', '2026-12-05',  497,  497, 'Current', N'Successor to Perry Barr (a different track).'),
 (N'HALL GREEN',      7, 'JSON+File', '2014-01-06', '2017-07-29', 1209, 1209, 'Former',  N'Track closed.'),
 (N'HARLOW',          8, 'JSON+File', '2014-01-10', '2026-12-04', 5694, 5694, 'Current', NULL),
 (N'HENLOW',          9, 'JSON+File', '2014-01-09', '2024-01-21', 3372, 3372, 'Former',  N'Track closed.'),
 (N'HOVE',           10, 'JSON+File', '2014-01-08', '2026-12-06', 5970, 5969, 'Current', N'JSON count includes the one meeting filed as BRIGHTON & HOVE.'),
 (N'BRIGHTON & HOVE',10, 'File only',  NULL,         NULL,           0,    1, 'Variant', N'File name only, one meeting on 2024-07-25. JSON trackName = Hove.'),
 (N'KINSLEY',        11, 'JSON+File', '2014-01-07', '2026-12-06', 4713, 4713, 'Current', NULL),
 (N'MONMORE',        12, 'JSON+File', '2014-01-06', '2026-12-05', 6910, 6910, 'Current', NULL),
 (N'NEWCASTLE',      13, 'JSON+File', '2014-01-07', '2026-12-05', 5808, 5808, 'Current', NULL),
 (N'NOTTINGHAM',     14, 'JSON+File', '2014-01-06', '2026-12-04', 4966, 4966, 'Current', NULL),
 (N'OXFORD',         15, 'JSON+File', '2022-08-16', '2026-04-03', 1620, 1620, 'Current', N'Track not racing since Apr 2026, but the name is unchanged.'),
 (N'PERRY BARR',     16, 'JSON+File', '2014-01-07', '2025-08-23', 4399, 4399, 'Former',  N'Track closed. Operation moved to Dunstall Park (TrackId 6).'),
 (N'PETERBOROUGH',   17, 'JSON+File', '2014-01-08', '2020-03-21', 1412, 1412, 'Former',  N'Track closed.'),
 (N'POOLE',          18, 'JSON+File', '2014-01-11', '2020-03-22', 2002, 2002, 'Former',  N'Track closed.'),
 (N'ROMFORD',        19, 'JSON+File', '2014-01-06', '2026-12-05', 5387, 5387, 'Current', NULL),
 (N'SHAWFIELD',      20, 'JSON+File', '2014-01-10', '2020-03-14', 1092, 1092, 'Former',  N'Track closed.'),
 (N'SHEFFIELD',      21, 'JSON+File', '2014-01-06', '2026-12-06', 5940, 5940, 'Current', NULL),
 (N'PELAW GRANGE',   22, 'JSON+File', '2014-01-10', '2024-12-15', 2083, 2608, 'Former',  N'JSON name until 15 Dec 2024. File names keep using it through 2026: 2,608 files = 2,083 Pelaw Grange + 525 Star Pelaw meetings.'),
 (N'STAR PELAW',     22, 'JSON+File', '2024-12-14', '2026-12-05',  527,    2, 'Current', N'Only the first two meetings (14-15 Dec 2024) have STAR PELAW in the file name.'),
 (N'MILDENHALL',     23, 'JSON+File', '2014-01-07', '2018-01-12',  378,  378, 'Former',  N'Same stadium as Suffolk Downs. 4-year gap and redevelopment, so check times are comparable.'),
 (N'SUFFOLK DOWNS',  23, 'JSON+File', '2022-01-12', '2026-04-02',  948,  948, 'Current', N'Track not racing since Apr 2026.'),
 (N'SUNDERLAND',     24, 'JSON+File', '2014-01-07', '2026-12-06', 5694, 5694, 'Current', NULL),
 (N'SWINDON',        25, 'JSON+File', '2014-01-06', '2025-12-27', 4371, 4371, 'Former',  N'Track closed.'),
 (N'TOWCESTER',      26, 'JSON+File', '2014-12-06', '2026-12-06', 4267, 4267, 'Current', N'No meetings Aug 2018 - May 2020.'),
 (N'THE VALLEY',     27, 'JSON+File', '2023-08-22', '2023-11-03',    7,    7, 'Former',  N'Pre-licence trials only.'),
 (N'VALLEY',         27, 'JSON+File', '2023-11-03', '2026-12-06',  958,  958, 'Current', NULL),
 (N'WIMBLEDON',      28, 'JSON+File', '2014-01-10', '2017-03-25',  560,  560, 'Former',  N'Track closed.'),
 (N'YARMOUTH',       29, 'JSON+File', '2014-01-06', '2026-12-06', 4277, 4277, 'Current', NULL);

/* -------------------------------------------------------------------------------------
   Example lookup used by a loader (staging table name is illustrative):

     SELECT s.*, m.TrackId, t.TrackName
     FROM   stg.Meeting s
     LEFT   JOIN dbo.GBGB_TrackNameMap m ON m.SourceName = UPPER(LTRIM(RTRIM(s.trackName)))
     LEFT   JOIN dbo.GBGB_Track        t ON t.TrackId    = m.TrackId;
     -- Any row with m.TrackId IS NULL is an unmapped name: add it here before loading.
   ------------------------------------------------------------------------------------- */
