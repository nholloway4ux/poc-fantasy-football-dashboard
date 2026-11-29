import os
os.chdir('/Users/nicholasholloway/Documents/__repos/__dev/__apps-typescript/dev-fantasy-football-dashboard/backend')
from dotenv import load_dotenv
load_dotenv()
from sources.yahoo_source import YahooSource

src = YahooSource()
team_id = src._my_team_id()
players = src._query.get_team_roster_player_info_by_week(team_id, 'current')
for p in players:
    stats = getattr(p, 'stats', None) or []
    sv = {}
    for s in stats:
        v = float(getattr(s, 'value', 0) or 0)
        if v > 0:
            sv[int(getattr(s, 'stat_id', -1))] = v
    if sv:
        print(p.full_name, p.primary_position, 'pts=' + str(p.player_points_value), 'stats=' + str(sv))
