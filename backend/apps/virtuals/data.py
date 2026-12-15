"""The five leagues and their 20 teams each: (name, short name, rating 1-100,
colour, second colour). Ratings only shape the expected goals and so the prices;
staff can change them in the admin. The real Bundesliga and Ligue 1 have 18
clubs, so each gets two well-known extra clubs to make 20 (38 matches a season).
Badges are drawn from the colours and short name: no club crest is used."""

LEAGUES = [
    ('epl', 'Premier League', 'England', '#3D195B'),
    ('laliga', 'La Liga', 'Spain', '#EE2523'),
    ('seriea', 'Serie A', 'Italy', '#008FD7'),
    ('bundesliga', 'Bundesliga', 'Germany', '#D20515'),
    ('ligue1', 'Ligue 1', 'France', '#091C3E'),
]

TEAMS = {
    'epl': [
        ('Arsenal', 'ARS', 88, '#EF0107', '#FFFFFF'), ('Aston Villa', 'AVL', 79, '#670E36', '#95BFE5'),
        ('Bournemouth', 'BOU', 72, '#DA291C', '#000000'), ('Brentford', 'BRE', 72, '#E30613', '#FFFFFF'),
        ('Brighton', 'BHA', 75, '#0057B8', '#FFFFFF'), ('Burnley', 'BUR', 62, '#6C1D45', '#99D6EA'),
        ('Chelsea', 'CHE', 84, '#034694', '#FFFFFF'), ('Crystal Palace', 'CRY', 73, '#1B458F', '#C4122E'),
        ('Everton', 'EVE', 69, '#003399', '#FFFFFF'), ('Fulham', 'FUL', 71, '#FFFFFF', '#000000'),
        ('Leeds United', 'LEE', 65, '#FFFFFF', '#1D428A'), ('Liverpool', 'LIV', 89, '#C8102E', '#F6EB61'),
        ('Manchester City', 'MCI', 90, '#6CABDD', '#1C2C5B'), ('Manchester United', 'MUN', 78, '#DA291C', '#FBE122'),
        ('Newcastle United', 'NEW', 80, '#241F20', '#FFFFFF'), ('Nottingham Forest', 'NFO', 74, '#DD0000', '#FFFFFF'),
        ('Sunderland', 'SUN', 63, '#EB172B', '#FFFFFF'), ('Tottenham Hotspur', 'TOT', 79, '#FFFFFF', '#132257'),
        ('West Ham United', 'WHU', 70, '#7A263A', '#1BB1E7'), ('Wolverhampton', 'WOL', 67, '#FDB913', '#231F20'),
    ],
    'laliga': [
        ('Alavés', 'ALA', 66, '#0057A8', '#FFFFFF'), ('Athletic Club', 'ATH', 77, '#EE2523', '#FFFFFF'),
        ('Atlético Madrid', 'ATM', 85, '#CB3524', '#FFFFFF'), ('Barcelona', 'BAR', 90, '#A50044', '#004D98'),
        ('Celta Vigo', 'CEL', 69, '#8AC3EE', '#FFFFFF'), ('Elche', 'ELC', 62, '#FFFFFF', '#05642C'),
        ('Espanyol', 'ESP', 65, '#007FC8', '#FFFFFF'), ('Getafe', 'GET', 66, '#005999', '#FFFFFF'),
        ('Girona', 'GIR', 70, '#CD2534', '#FFFFFF'), ('Levante', 'LEV', 61, '#B4053F', '#004C9A'),
        ('Mallorca', 'MLL', 66, '#E20613', '#000000'), ('Osasuna', 'OSA', 67, '#D91A21', '#0A346F'),
        ('Rayo Vallecano', 'RAY', 67, '#FFFFFF', '#E53027'), ('Real Betis', 'BET', 76, '#00954C', '#FFFFFF'),
        ('Real Madrid', 'RMA', 91, '#FFFFFF', '#FEBE10'), ('Real Oviedo', 'OVI', 60, '#0065B3', '#FFFFFF'),
        ('Real Sociedad', 'RSO', 73, '#0067B1', '#FFFFFF'), ('Sevilla', 'SEV', 70, '#FFFFFF', '#D4021D'),
        ('Valencia', 'VAL', 68, '#FFFFFF', '#000000'), ('Villarreal', 'VIL', 78, '#FFE667', '#005187'),
    ],
    'seriea': [
        ('Atalanta', 'ATA', 80, '#1E71B8', '#000000'), ('Bologna', 'BOL', 75, '#1A2F48', '#A21C26'),
        ('Cagliari', 'CAG', 64, '#A50B33', '#002350'), ('Como', 'COM', 73, '#0060A9', '#FFFFFF'),
        ('Cremonese', 'CRE', 61, '#E2001A', '#909090'), ('Fiorentina', 'FIO', 72, '#482E92', '#FFFFFF'),
        ('Genoa', 'GEN', 65, '#AD1919', '#002147'), ('Hellas Verona', 'VER', 62, '#005395', '#FFE74A'),
        ('Inter', 'INT', 87, '#0068A8', '#000000'), ('Juventus', 'JUV', 83, '#FFFFFF', '#000000'),
        ('Lazio', 'LAZ', 76, '#87D8F7', '#FFFFFF'), ('Lecce', 'LEC', 61, '#FFED00', '#E2001A'),
        ('AC Milan', 'MIL', 82, '#FB090B', '#000000'), ('Napoli', 'NAP', 86, '#12A0D7', '#FFFFFF'),
        ('Parma', 'PAR', 63, '#FFDD00', '#1B4A9C'), ('Pisa', 'PIS', 60, '#000000', '#0055A4'),
        ('Roma', 'ROM', 80, '#8E1F2F', '#F0BC42'), ('Sassuolo', 'SAS', 65, '#00A752', '#000000'),
        ('Torino', 'TOR', 68, '#8A1E03', '#FFFFFF'), ('Udinese', 'UDI', 66, '#FFFFFF', '#000000'),
    ],
    'bundesliga': [
        ('Augsburg', 'FCA', 66, '#BA3733', '#46714D'), ('Union Berlin', 'FCU', 69, '#EB1923', '#FFFFFF'),
        ('Werder Bremen', 'SVW', 68, '#1D9053', '#FFFFFF'), ('Borussia Dortmund', 'BVB', 84, '#FDE100', '#000000'),
        ('Eintracht Frankfurt', 'SGE', 77, '#E1000F', '#000000'), ('Freiburg', 'SCF', 72, '#000000', '#E2001A'),
        ('Hamburger SV', 'HSV', 64, '#0A3F86', '#FFFFFF'), ('Heidenheim', 'FCH', 60, '#E2001A', '#003B79'),
        ('Hoffenheim', 'TSG', 71, '#1961B5', '#FFFFFF'), ('Köln', 'KOE', 64, '#FFFFFF', '#ED1C24'),
        ('RB Leipzig', 'RBL', 81, '#FFFFFF', '#DD0741'), ('Bayer Leverkusen', 'B04', 83, '#E32221', '#000000'),
        ('Mainz', 'M05', 68, '#C3141E', '#FFFFFF'), ('Borussia Mönchengladbach', 'BMG', 69, '#FFFFFF', '#000000'),
        ('Bayern Munich', 'FCB', 92, '#DC052D', '#FFFFFF'), ('St. Pauli', 'STP', 61, '#624839', '#FFFFFF'),
        ('Stuttgart', 'VFB', 77, '#FFFFFF', '#E32219'), ('Wolfsburg', 'WOB', 69, '#65B32E', '#FFFFFF'),
        ('Schalke 04', 'S04', 63, '#004D9D', '#FFFFFF'), ('Hertha BSC', 'BSC', 62, '#005CA9', '#FFFFFF'),
    ],
    'ligue1': [
        ('Paris Saint-Germain', 'PSG', 91, '#004170', '#DA291C'), ('Marseille', 'OM', 80, '#2FAEE0', '#FFFFFF'),
        ('Monaco', 'ASM', 78, '#E7182A', '#FFFFFF'), ('Nice', 'NIC', 73, '#C8102E', '#000000'),
        ('Lille', 'LOS', 77, '#E01E13', '#24216A'), ('Lyon', 'OL', 76, '#FFFFFF', '#1B3F8E'),
        ('Strasbourg', 'RCS', 72, '#009FE3', '#FFFFFF'), ('Lens', 'RCL', 74, '#EC1C24', '#FFE500'),
        ('Brest', 'SB29', 68, '#E30613', '#FFFFFF'), ('Toulouse', 'TFC', 67, '#3E2C56', '#FFFFFF'),
        ('Auxerre', 'AJA', 62, '#FFFFFF', '#004C9A'), ('Rennes', 'SRFC', 71, '#E13327', '#000000'),
        ('Nantes', 'FCN', 64, '#FCD405', '#00A25E'), ('Angers', 'SCO', 61, '#FFFFFF', '#000000'),
        ('Le Havre', 'HAC', 61, '#8CBBE7', '#13294B'), ('Lorient', 'FCL', 62, '#F58113', '#000000'),
        ('Paris FC', 'PFC', 64, '#1C2D5C', '#FFFFFF'), ('Metz', 'FCM', 60, '#A7193D', '#FFFFFF'),
        ('Saint-Étienne', 'ASSE', 63, '#009A44', '#FFFFFF'), ('Montpellier', 'MHSC', 62, '#F26522', '#003E7E'),
    ],
}
