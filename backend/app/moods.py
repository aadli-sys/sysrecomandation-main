MOODS = {
    'exciting': {'id': 'exciting', 'name': 'Exciting', 'tagline': 'High-stakes battles, fast pacing, and adrenaline.',
                 'genres': ['Action', 'Adventure', 'Sports', 'Sci-Fi'], 'tags': ['battles', 'fast-paced', 'epic', 'shounen', 'adrenaline'], 'year_max': None},
    'emotional': {'id': 'emotional', 'name': 'Emotional', 'tagline': 'Deep character journeys, bittersweet arcs, and catharsis.',
                  'genres': ['Drama', 'Slice of Life', 'Romance'], 'tags': ['emotional', 'coming-of-age', 'grief', 'heartwarming', 'character-study'], 'year_max': None},
    'relaxing': {'id': 'relaxing', 'name': 'Relaxing', 'tagline': 'Soothing atmospheres, gentle pacing, and cozy worlds.',
                 'genres': ['Slice of Life', 'Adventure', 'Fantasy'], 'tags': ['cozy', 'iyashikei', 'episodic', 'calm', 'wholesome'], 'year_max': None},
    'dark': {'id': 'dark', 'name': 'Dark', 'tagline': 'Psychological tension, moral ambiguity, and grim stakes.',
             'genres': ['Psychological', 'Thriller', 'Horror', 'Mystery'], 'tags': ['dark', 'seinen', 'mind-games', 'tragedy', 'gritty'], 'year_max': None},
    'funny': {'id': 'funny', 'name': 'Funny', 'tagline': 'Sharp comedy, chaotic ensembles, and feel-good laughs.',
              'genres': ['Comedy'], 'tags': ['comedy', 'parody', 'romcom', 'music', 'wholesome'], 'year_max': None},
    'romantic': {'id': 'romantic', 'name': 'Romantic', 'tagline': 'Slow burns, chemistry, and heartfelt relationships.',
                 'genres': ['Romance', 'Drama', 'Comedy'], 'tags': ['romance', 'romcom', 'relationships', 'school', 'heartwarming'], 'year_max': None},
    'inspiring': {'id': 'inspiring', 'name': 'Inspiring', 'tagline': 'Grit, teamwork, and rising above impossible odds.',
                  'genres': ['Sports', 'Drama', 'Fantasy', 'Music'], 'tags': ['teamwork', 'perseverance', 'ambition', 'growth', 'coming-of-age'], 'year_max': None},
    'nostalgic': {'id': 'nostalgic', 'name': 'Nostalgic', 'tagline': 'Timeless classics and golden-era atmosphere (pre-2010).',
                  'genres': ['Sci-Fi', 'Adventure', 'Drama', 'Fantasy'], 'tags': ['classic', 'retro', '90s', '2000s', 'philosophical'], 'year_max': 2009},
}


def list_moods():
    return list(MOODS.values())


def get_mood(mood_id: str):
    return MOODS.get(mood_id.lower().strip())
