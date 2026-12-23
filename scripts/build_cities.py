#!/usr/bin/env python3
"""Generate compact offline city data module (source/CityData.mc) for Garmin Connect IQ.

Produces a memory-efficient Monkey C module using:
  - CITY_COORDS: ByteArray storing 4 bytes per city:
        lat_u16 = round((lat + 90.0) * 100)   [0..18000]
        lon_u16 = round((lon + 180.0) * 100)  [0..36000]
    (big-endian uint16 pairs -> 4 bytes/city, zero object overhead)
  - CITY_NAMES: Single '|'-delimited String formatted as "City:CC|City:CC|..."
    decoded ONLY once for the winning nearest city index.

Run from project root:
    python scripts/build_cities.py
"""

from pathlib import Path

# Curated dataset of ~360 major world cities covering every continent and region.
# Format: (name, ISO 3166-1 alpha-2 country code, latitude, longitude)
CITIES = [
    # --- North America ---
    ("New York", "US", 40.71, -74.01),
    ("Los Angeles", "US", 34.05, -118.24),
    ("Chicago", "US", 41.88, -87.63),
    ("Houston", "US", 29.76, -95.37),
    ("Phoenix", "US", 33.45, -112.07),
    ("Philadelphia", "US", 39.95, -75.17),
    ("San Antonio", "US", 29.42, -98.49),
    ("San Diego", "US", 32.72, -117.16),
    ("Dallas", "US", 32.78, -96.80),
    ("San Francisco", "US", 37.77, -122.42),
    ("Austin", "US", 30.27, -97.74),
    ("Seattle", "US", 47.61, -122.33),
    ("Denver", "US", 39.74, -104.99),
    ("Boston", "US", 42.36, -71.06),
    ("Miami", "US", 25.76, -80.19),
    ("Atlanta", "US", 33.75, -84.39),
    ("Washington DC", "US", 38.91, -77.04),
    ("Detroit", "US", 42.33, -83.05),
    ("Minneapolis", "US", 44.98, -93.27),
    ("Portland", "US", 45.52, -122.68),
    ("Las Vegas", "US", 36.17, -115.14),
    ("Salt Lake City", "US", 40.76, -111.89),
    ("New Orleans", "US", 29.95, -90.07),
    ("Nashville", "US", 36.16, -86.78),
    ("Charlotte", "US", 35.23, -80.84),
    ("Orlando", "US", 28.54, -81.38),
    ("Tampa", "US", 27.95, -82.46),
    ("Pittsburgh", "US", 40.44, -80.00),
    ("St. Louis", "US", 38.63, -90.20),
    ("Kansas City", "US", 39.10, -94.58),
    ("Boise", "US", 43.62, -116.20),
    ("Albuquerque", "US", 35.08, -106.65),
    ("Anchorage", "US", 61.22, -149.90),
    ("Fairbanks", "US", 64.84, -147.72),
    ("Honolulu", "US", 21.31, -157.86),
    ("Toronto", "CA", 43.65, -79.38),
    ("Montreal", "CA", 45.50, -73.57),
    ("Vancouver", "CA", 49.28, -123.12),
    ("Calgary", "CA", 51.05, -114.07),
    ("Edmonton", "CA", 53.55, -113.49),
    ("Ottawa", "CA", 45.42, -75.70),
    ("Winnipeg", "CA", 49.90, -97.14),
    ("Quebec City", "CA", 46.81, -71.21),
    ("Halifax", "CA", 44.65, -63.57),
    ("St. John's", "CA", 47.56, -52.71),
    ("Whitehorse", "CA", 60.72, -135.05),
    ("Yellowknife", "CA", 62.45, -114.37),
    ("Nuuk", "GL", 64.18, -51.72),
    ("Reykjavik", "IS", 64.15, -21.94),
    ("Mexico City", "MX", 19.43, -99.13),
    ("Guadalajara", "MX", 20.66, -103.35),
    ("Monterrey", "MX", 25.69, -100.32),
    ("Tijuana", "MX", 32.51, -117.04),
    ("Cancun", "MX", 21.16, -86.85),
    ("Merida", "MX", 20.97, -89.59),
    ("Havana", "CU", 23.11, -82.37),
    ("Nassau", "BS", 25.05, -77.35),
    ("Kingston", "JM", 18.00, -76.79),
    ("Port-au-Prince", "HT", 18.59, -72.31),
    ("Santo Domingo", "DO", 18.49, -69.93),
    ("San Juan", "PR", 18.47, -66.11),
    ("Guatemala City", "GT", 14.63, -90.51),
    ("San Salvador", "SV", 13.69, -89.22),
    ("Tegucigalpa", "HN", 14.07, -87.19),
    ("Managua", "NI", 12.11, -86.24),
    ("San Jose", "CR", 9.93, -84.09),
    ("Panama City", "PA", 8.98, -79.52),

    # --- South America ---
    ("Bogota", "CO", 4.71, -74.07),
    ("Medellin", "CO", 6.24, -75.56),
    ("Cali", "CO", 3.45, -76.53),
    ("Caracas", "VE", 10.48, -66.90),
    ("Maracaibo", "VE", 10.65, -71.64),
    ("Georgetown", "GY", 6.80, -58.16),
    ("Paramaribo", "SR", 5.85, -55.20),
    ("Cayenne", "GF", 4.92, -52.31),
    ("Quito", "EC", -0.18, -78.47),
    ("Guayaquil", "EC", -2.17, -79.92),
    ("Lima", "PE", -12.05, -77.04),
    ("Cusco", "PE", -13.53, -71.97),
    ("Arequipa", "PE", -16.41, -71.54),
    ("Iquitos", "PE", -3.75, -73.25),
    ("La Paz", "BO", -16.49, -68.12),
    ("Santa Cruz", "BO", -17.78, -63.18),
    ("Santiago", "CL", -33.45, -70.67),
    ("Valparaiso", "CL", -33.05, -71.61),
    ("Antofagasta", "CL", -23.65, -70.40),
    ("Punta Arenas", "CL", -53.16, -70.91),
    ("Buenos Aires", "AR", -34.60, -58.38),
    ("Cordoba", "AR", -31.42, -64.18),
    ("Rosario", "AR", -32.94, -60.65),
    ("Mendoza", "AR", -32.89, -68.85),
    ("Ushuaia", "AR", -54.80, -68.30),
    ("Montevideo", "UY", -34.90, -56.16),
    ("Asuncion", "PY", -25.26, -57.58),
    ("Sao Paulo", "BR", -23.55, -46.63),
    ("Rio de Janeiro", "BR", -22.91, -43.17),
    ("Brasilia", "BR", -15.79, -47.88),
    ("Salvador", "BR", -12.97, -38.50),
    ("Fortaleza", "BR", -3.73, -38.53),
    ("Belo Horizonte", "BR", -19.92, -43.94),
    ("Manaus", "BR", -3.12, -60.02),
    ("Recife", "BR", -8.05, -34.88),
    ("Belem", "BR", -1.46, -48.49),
    ("Porto Alegre", "BR", -30.03, -51.22),
    ("Curitiba", "BR", -25.43, -49.27),
    ("Cuiaba", "BR", -15.60, -56.10),

    # --- Europe ---
    ("London", "GB", 51.51, -0.13),
    ("Manchester", "GB", 53.48, -2.24),
    ("Birmingham", "GB", 52.49, -1.90),
    ("Edinburgh", "GB", 55.95, -3.19),
    ("Glasgow", "GB", 55.86, -4.25),
    ("Belfast", "GB", 54.60, -5.93),
    ("Dublin", "IE", 53.35, -6.26),
    ("Lisbon", "PT", 38.72, -9.14),
    ("Porto", "PT", 41.15, -8.61),
    ("Madrid", "ES", 40.42, -3.70),
    ("Barcelona", "ES", 41.39, 2.17),
    ("Seville", "ES", 37.39, -5.98),
    ("Valencia", "ES", 39.47, -0.38),
    ("Bilbao", "ES", 43.26, -2.93),
    ("Palma", "ES", 39.57, 2.65),
    ("Paris", "FR", 48.86, 2.35),
    ("Marseille", "FR", 43.30, 5.37),
    ("Lyon", "FR", 45.76, 4.84),
    ("Toulouse", "FR", 43.60, 1.44),
    ("Nice", "FR", 43.71, 7.26),
    ("Bordeaux", "FR", 44.84, -0.58),
    ("Brussels", "BE", 50.85, 4.35),
    ("Amsterdam", "NL", 52.37, 4.90),
    ("Rotterdam", "NL", 51.92, 4.48),
    ("Luxembourg", "LU", 49.61, 6.13),
    ("Zurich", "CH", 47.37, 8.54),
    ("Geneva", "CH", 46.20, 6.14),
    ("Berlin", "DE", 52.52, 13.41),
    ("Munich", "DE", 48.14, 11.58),
    ("Hamburg", "DE", 53.55, 9.99),
    ("Frankfurt", "DE", 50.11, 8.68),
    ("Cologne", "DE", 50.94, 6.96),
    ("Stuttgart", "DE", 48.78, 9.18),
    ("Copenhagen", "DK", 55.68, 12.57),
    ("Oslo", "NO", 59.91, 10.75),
    ("Bergen", "NO", 60.39, 5.32),
    ("Tromso", "NO", 69.65, 18.96),
    ("Stockholm", "SE", 59.33, 18.07),
    ("Gothenburg", "SE", 57.71, 11.97),
    ("Helsinki", "FI", 60.17, 24.94),
    ("Tampere", "FI", 61.50, 23.79),
    ("Rovaniemi", "FI", 66.50, 25.73),
    ("Tallinn", "EE", 59.44, 24.75),
    ("Riga", "LV", 56.95, 24.11),
    ("Vilnius", "LT", 54.69, 25.28),
    ("Warsaw", "PL", 52.23, 21.01),
    ("Krakow", "PL", 50.06, 19.95),
    ("Gdansk", "PL", 54.35, 18.65),
    ("Wroclaw", "PL", 51.11, 17.04),
    ("Prague", "CZ", 50.08, 14.44),
    ("Bratislava", "SK", 48.15, 17.11),
    ("Vienna", "AT", 48.21, 16.37),
    ("Budapest", "HU", 47.50, 19.04),
    ("Bucharest", "RO", 44.43, 26.10),
    ("Cluj-Napoca", "RO", 46.77, 23.62),
    ("Timisoara", "RO", 45.75, 21.21),
    ("Iasi", "RO", 47.16, 27.59),
    ("Constanta", "RO", 44.17, 28.63),
    ("Brasov", "RO", 45.65, 25.60),
    ("Sofia", "BG", 42.70, 23.32),
    ("Belgrade", "RS", 44.79, 20.45),
    ("Zagreb", "HR", 45.82, 15.98),
    ("Ljubljana", "SI", 46.06, 14.51),
    ("Sarajevo", "BA", 43.86, 18.41),
    ("Skopje", "MK", 42.00, 21.43),
    ("Tirana", "AL", 41.33, 19.82),
    ("Chisinau", "MD", 47.01, 28.86),
    ("Athens", "GR", 37.98, 23.73),
    ("Thessaloniki", "GR", 40.64, 22.94),
    ("Heraklion", "GR", 35.34, 25.14),
    ("Rome", "IT", 41.90, 12.50),
    ("Milan", "IT", 45.46, 9.19),
    ("Naples", "IT", 40.85, 14.27),
    ("Turin", "IT", 45.07, 7.69),
    ("Palermo", "IT", 38.12, 13.36),
    ("Florence", "IT", 43.77, 11.26),
    ("Venice", "IT", 45.44, 12.32),
    ("Valletta", "MT", 35.90, 14.51),
    ("Kyiv", "UA", 50.45, 30.52),
    ("Lviv", "UA", 49.84, 24.03),
    ("Odesa", "UA", 46.48, 30.72),
    ("Kharkiv", "UA", 49.99, 36.23),
    ("Minsk", "BY", 53.90, 27.57),
    ("Moscow", "RU", 55.76, 37.62),
    ("St Petersburg", "RU", 59.93, 30.34),
    ("Kazan", "RU", 55.83, 49.07),
    ("Rostov", "RU", 47.24, 39.70),
    ("Sochi", "RU", 43.60, 39.73),
    ("Murmansk", "RU", 68.97, 33.08),
    ("Yekaterinburg", "RU", 56.84, 60.61),
    ("Omsk", "RU", 54.99, 73.37),
    ("Novosibirsk", "RU", 55.01, 82.93),
    ("Krasnoyarsk", "RU", 56.01, 92.89),
    ("Irkutsk", "RU", 52.29, 104.28),
    ("Yakutsk", "RU", 62.04, 129.68),
    ("Vladivostok", "RU", 43.12, 131.89),
    ("Magadan", "RU", 59.56, 150.80),

    # --- Africa ---
    ("Cairo", "EG", 30.04, 31.24),
    ("Alexandria", "EG", 31.20, 29.92),
    ("Luxor", "EG", 25.69, 32.64),
    ("Tripoli", "LY", 32.89, 13.19),
    ("Tunis", "TN", 36.81, 10.18),
    ("Algiers", "DZ", 36.75, 3.06),
    ("Casablanca", "MA", 33.57, -7.59),
    ("Marrakech", "MA", 31.63, -7.98),
    ("Rabat", "MA", 34.02, -6.84),
    ("Dakar", "SN", 14.72, -17.47),
    ("Nouakchott", "MR", 18.07, -15.96),
    ("Bamako", "ML", 12.64, -8.00),
    ("Conakry", "GN", 9.64, -13.58),
    ("Freetown", "SL", 8.47, -13.23),
    ("Monrovia", "LR", 6.31, -10.80),
    ("Abidjan", "CI", 5.36, -4.01),
    ("Accra", "GH", 5.60, -0.19),
    ("Lagos", "NG", 6.52, 3.38),
    ("Abuja", "NG", 9.08, 7.40),
    ("Kano", "NG", 12.00, 8.59),
    ("Douala", "CM", 4.05, 9.77),
    ("Yaounde", "CM", 3.85, 11.50),
    ("Libreville", "GA", 0.42, 9.47),
    ("Kinshasa", "CD", -4.44, 15.27),
    ("Lubumbashi", "CD", -11.69, 27.50),
    ("Brazzaville", "CG", -4.27, 15.24),
    ("Bangui", "CF", 4.39, 18.56),
    ("N'Djamena", "TD", 12.13, 15.05),
    ("Niamey", "NE", 13.51, 2.13),
    ("Ouagadougou", "BF", 12.37, -1.52),
    ("Khartoum", "SD", 15.50, 32.56),
    ("Juba", "SS", 4.85, 31.58),
    ("Addis Ababa", "ET", 9.03, 38.74),
    ("Asmara", "ER", 15.32, 38.93),
    ("Djibouti", "DJ", 11.57, 43.15),
    ("Mogadishu", "SO", 2.05, 45.32),
    ("Nairobi", "KE", -1.29, 36.82),
    ("Mombasa", "KE", -4.04, 39.67),
    ("Kampala", "UG", 0.35, 32.58),
    ("Kigali", "RW", -1.94, 30.06),
    ("Dar es Salaam", "TZ", -6.79, 39.21),
    ("Zanzibar", "TZ", -6.16, 39.19),
    ("Luanda", "AO", -8.84, 13.23),
    ("Lusaka", "ZM", -15.39, 28.32),
    ("Lilongwe", "MW", -13.96, 33.77),
    ("Harare", "ZW", -17.83, 31.05),
    ("Maputo", "MZ", -25.97, 32.57),
    ("Antananarivo", "MG", -18.88, 47.51),
    ("Port Louis", "MU", -20.16, 57.50),
    ("Gaborone", "BW", -24.63, 25.92),
    ("Windhoek", "NA", -22.56, 17.07),
    ("Johannesburg", "ZA", -26.20, 28.05),
    ("Pretoria", "ZA", -25.75, 28.23),
    ("Cape Town", "ZA", -33.92, 18.42),
    ("Durban", "ZA", -29.86, 31.02),
    ("Port Elizabeth", "ZA", -33.96, 25.60),

    # --- Middle East & Central Asia ---
    ("Istanbul", "TR", 41.01, 28.98),
    ("Ankara", "TR", 39.93, 32.86),
    ("Izmir", "TR", 38.42, 27.14),
    ("Antalya", "TR", 36.90, 30.71),
    ("Nicosia", "CY", 35.19, 33.38),
    ("Beirut", "LB", 33.89, 35.50),
    ("Damascus", "SY", 33.51, 36.28),
    ("Amman", "JO", 31.95, 35.93),
    ("Jerusalem", "IL", 31.77, 35.21),
    ("Tel Aviv", "IL", 32.09, 34.78),
    ("Baghdad", "IQ", 33.31, 44.37),
    ("Basra", "IQ", 30.51, 47.78),
    ("Kuwait City", "KW", 29.38, 47.98),
    ("Riyadh", "SA", 24.71, 46.68),
    ("Jeddah", "SA", 21.49, 39.19),
    ("Mecca", "SA", 21.39, 39.86),
    ("Dammam", "SA", 26.42, 50.09),
    ("Doha", "QA", 25.29, 51.53),
    ("Manama", "BH", 26.23, 50.59),
    ("Abu Dhabi", "AE", 24.45, 54.38),
    ("Dubai", "AE", 25.20, 55.27),
    ("Muscat", "OM", 23.59, 58.38),
    ("Sanaa", "YE", 15.37, 44.19),
    ("Aden", "YE", 12.79, 45.02),
    ("Tehran", "IR", 35.69, 51.39),
    ("Isfahan", "IR", 32.65, 51.67),
    ("Mashhad", "IR", 36.26, 59.62),
    ("Shiraz", "IR", 29.59, 52.58),
    ("Tabriz", "IR", 38.08, 46.29),
    ("Tbilisi", "GE", 41.72, 44.83),
    ("Yerevan", "AM", 40.18, 44.51),
    ("Baku", "AZ", 40.41, 49.87),
    ("Ashgabat", "TM", 37.96, 58.33),
    ("Tashkent", "UZ", 41.30, 69.24),
    ("Samarkand", "UZ", 39.65, 66.96),
    ("Dushanbe", "TJ", 38.56, 68.79),
    ("Bishkek", "KG", 42.87, 74.57),
    ("Almaty", "KZ", 43.22, 76.85),
    ("Astana", "KZ", 51.17, 71.45),
    ("Kabul", "AF", 34.56, 69.21),

    # --- South Asia ---
    ("Karachi", "PK", 24.86, 67.00),
    ("Lahore", "PK", 31.52, 74.36),
    ("Islamabad", "PK", 33.68, 73.05),
    ("New Delhi", "IN", 28.61, 77.21),
    ("Mumbai", "IN", 19.08, 72.88),
    ("Bengaluru", "IN", 12.97, 77.59),
    ("Hyderabad", "IN", 17.39, 78.49),
    ("Chennai", "IN", 13.08, 80.27),
    ("Kolkata", "IN", 22.57, 88.36),
    ("Ahmedabad", "IN", 23.02, 72.57),
    ("Pune", "IN", 18.52, 73.86),
    ("Jaipur", "IN", 26.91, 75.79),
    ("Lucknow", "IN", 26.85, 80.95),
    ("Kochi", "IN", 9.93, 76.27),
    ("Colombo", "LK", 6.93, 79.86),
    ("Male", "MV", 4.18, 73.51),
    ("Kathmandu", "NP", 27.72, 85.32),
    ("Thimphu", "BT", 27.47, 89.64),
    ("Dhaka", "BD", 23.81, 90.41),
    ("Chittagong", "BD", 22.36, 91.78),

    # --- East & Southeast Asia ---
    ("Ulaanbaatar", "MN", 47.89, 106.91),
    ("Beijing", "CN", 39.90, 116.41),
    ("Shanghai", "CN", 31.23, 121.47),
    ("Guangzhou", "CN", 23.13, 113.26),
    ("Shenzhen", "CN", 22.54, 114.06),
    ("Chongqing", "CN", 29.56, 106.55),
    ("Chengdu", "CN", 30.57, 104.07),
    ("Xi'an", "CN", 34.34, 108.94),
    ("Wuhan", "CN", 30.59, 114.31),
    ("Hangzhou", "CN", 30.27, 120.16),
    ("Nanjing", "CN", 32.06, 118.80),
    ("Tianjin", "CN", 39.08, 117.20),
    ("Harbin", "CN", 45.80, 126.53),
    ("Shenyang", "CN", 41.80, 123.43),
    ("Kunming", "CN", 25.04, 102.83),
    ("Urumqi", "CN", 43.83, 87.62),
    ("Lhasa", "CN", 29.65, 91.17),
    ("Hong Kong", "HK", 22.32, 114.17),
    ("Macau", "MO", 22.20, 113.54),
    ("Taipei", "TW", 25.03, 121.57),
    ("Kaohsiung", "TW", 22.63, 120.30),
    ("Seoul", "KR", 37.57, 126.98),
    ("Busan", "KR", 35.18, 129.08),
    ("Pyongyang", "KP", 39.04, 125.76),
    ("Tokyo", "JP", 35.68, 139.65),
    ("Osaka", "JP", 34.69, 135.50),
    ("Nagoya", "JP", 35.18, 136.91),
    ("Sapporo", "JP", 43.06, 141.35),
    ("Fukuoka", "JP", 33.59, 130.40),
    ("Naha", "JP", 26.21, 127.68),
    ("Yangon", "MM", 16.84, 96.17),
    ("Mandalay", "MM", 21.96, 96.09),
    ("Bangkok", "TH", 13.76, 100.50),
    ("Chiang Mai", "TH", 18.79, 98.99),
    ("Phuket", "TH", 7.88, 98.39),
    ("Vientiane", "LA", 17.97, 102.63),
    ("Phnom Penh", "KH", 11.56, 104.92),
    ("Hanoi", "VN", 21.03, 105.83),
    ("Ho Chi Minh", "VN", 10.82, 106.63),
    ("Da Nang", "VN", 16.05, 108.20),
    ("Kuala Lumpur", "MY", 3.14, 101.69),
    ("Kota Kinabalu", "MY", 5.98, 116.07),
    ("Singapore", "SG", 1.35, 103.82),
    ("Bandar Seri Beg", "BN", 4.90, 114.94),
    ("Jakarta", "ID", -6.21, 106.85),
    ("Surabaya", "ID", -7.25, 112.75),
    ("Medan", "ID", 3.60, 98.67),
    ("Denpasar", "ID", -8.67, 115.21),
    ("Makassar", "ID", -5.15, 119.43),
    ("Jayapura", "ID", -2.53, 140.72),
    ("Dili", "TL", -8.56, 125.57),
    ("Manila", "PH", 14.60, 120.98),
    ("Cebu", "PH", 10.32, 123.89),
    ("Davao", "PH", 7.19, 125.46),

    # --- Oceania & Pacific ---
    ("Sydney", "AU", -33.87, 151.21),
    ("Melbourne", "AU", -37.81, 144.96),
    ("Brisbane", "AU", -27.47, 153.03),
    ("Perth", "AU", -31.95, 115.86),
    ("Adelaide", "AU", -34.93, 138.60),
    ("Canberra", "AU", -35.28, 149.13),
    ("Darwin", "AU", -12.46, 130.84),
    ("Cairns", "AU", -16.92, 145.77),
    ("Alice Springs", "AU", -23.70, 133.88),
    ("Hobart", "AU", -42.88, 147.33),
    ("Auckland", "NZ", -36.85, 174.76),
    ("Wellington", "NZ", -41.29, 174.78),
    ("Christchurch", "NZ", -43.53, 172.64),
    ("Port Moresby", "PG", -9.44, 147.18),
    ("Suva", "FJ", -18.14, 178.44),
    ("Noumea", "NC", -22.28, 166.46),
    ("Papeete", "PF", -17.55, -149.56),
    ("Apia", "WS", -13.83, -171.76),
    ("Hagåtña", "GU", 13.47, 144.75),
]


def encode_coord(lat: float, lon: float) -> tuple[int, int]:
    lat_u = max(0, min(18000, int(round((lat + 90.0) * 100.0))))
    lon_u = max(0, min(36000, int(round((lon + 180.0) * 100.0))))
    return lat_u, lon_u


def sanitize_ascii(text: str) -> str:
    """Keep city names compact and safe for Connect IQ bitmap fonts."""
    replacements = {
        "å": "a",
        "ñ": "n",
        "é": "e",
        "ü": "u",
        "ö": "o",
        "ä": "a",
    }
    out = text
    for src, dst in replacements.items():
        out = out.replace(src, dst).replace(src.upper(), dst.upper())
    return out.replace("|", " ").replace(":", " ").replace('"', "'")


def generate_city_data(output_path: Path) -> None:
    coord_bytes = []
    name_entries = []

    for name, cc, lat, lon in CITIES:
        lat_u, lon_u = encode_coord(lat, lon)
        coord_bytes.extend([
            (lat_u >> 8) & 0xFF,
            lat_u & 0xFF,
            (lon_u >> 8) & 0xFF,
            lon_u & 0xFF,
        ])
        clean_name = sanitize_ascii(name)
        clean_cc = cc.upper().strip()[:2]
        name_entries.append(f"{clean_name}:{clean_cc}")

    count = len(CITIES)
    packed_names = "|".join(name_entries)

    # Format ByteArray literal in clean rows of 16 bytes
    byte_lines = []
    for i in range(0, len(coord_bytes), 16):
        chunk = coord_bytes[i : i + 16]
        byte_lines.append("        " + ", ".join(f"0x{b:02X}" for b in chunk))
    coords_body = ",\n".join(byte_lines)

    # Split packed string into readable concatenated literals (~80 chars each)
    str_chunks = []
    cur = ""
    for entry in name_entries:
        token = entry if not cur else "|" + entry
        if len(cur) + len(token) > 78:
            str_chunks.append(cur)
            cur = token
        else:
            cur += token
    if cur:
        str_chunks.append(cur)

    names_body = " +\n        ".join(f'"{c}"' for c in str_chunks)

    mc_source = f"""// AUTO-GENERATED by scripts/build_cities.py - DO NOT EDIT BY HAND.
// {count} major world cities packed for low RAM usage on instinct3solar45mm.
//
// Coordinates: big-endian uint16 pairs in CITY_COORDS (4 bytes per city):
//   latDeg = ((hi << 8 | lo) / 100.0) - 90.0
//   lonDeg = ((hi << 8 | lo) / 100.0) - 180.0
// Names: single '|'-delimited String ("City:CC|...") decoded only on match.

import Toybox.Lang;

module CityData {{

    const COUNT as Number = {count};

    const CITY_COORDS as ByteArray = [
{coords_body}
    ]b;

    const CITY_NAMES as String =
        {names_body};

    // Extract [cityName, countryCode] for a given city index without allocating
    // arrays for the whole dataset.
    function getCityLabel(index as Number) as Array<String> {{
        var start = 0;
        var current = 0;
        var totalLen = CITY_NAMES.length();
        var i = 0;

        while (i < totalLen) {{
            var ch = CITY_NAMES.substring(i, i + 1);
            if (ch != null && ch.equals("|")) {{
                if (current == index) {{
                    var slice = CITY_NAMES.substring(start, i);
                    return _splitEntry(slice != null ? slice : "Unknown:--");
                }}
                current++;
                start = i + 1;
            }}
            i++;
        }}

        if (current == index && start < totalLen) {{
            var tail = CITY_NAMES.substring(start, totalLen);
            return _splitEntry(tail != null ? tail : "Unknown:--");
        }}

        return ["Unknown", "--"];
    }}

    function _splitEntry(entry as String) as Array<String> {{
        var colon = entry.find(":");
        if (colon == null) {{
            return [entry, "--"];
        }}
        var name = entry.substring(0, colon);
        var cc = entry.substring(colon + 1, entry.length());
        return [name != null ? name : "Unknown", cc != null ? cc : "--"];
    }}

    function getLatDeg(index as Number) as Float {{
        var off = index * 4;
        var raw = (CITY_COORDS[off] << 8) | CITY_COORDS[off + 1];
        return (raw.toFloat() / 100.0f) - 90.0f;
    }}

    function getLonDeg(index as Number) as Float {{
        var off = index * 4;
        var raw = (CITY_COORDS[off + 2] << 8) | CITY_COORDS[off + 3];
        return (raw.toFloat() / 100.0f) - 180.0f;
    }}
}}
"""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(mc_source, encoding="utf-8")

    print(f"Generated {output_path}")
    print(f"  Cities:        {count}")
    print(f"  Coords bytes:  {len(coord_bytes)} bytes")
    print(f"  Names bytes:   {len(packed_names.encode('utf-8'))} bytes")
    print(f"  Total data:    {len(coord_bytes) + len(packed_names.encode('utf-8'))} bytes")


if __name__ == "__main__":
    project_root = Path(__file__).resolve().parent.parent
    generate_city_data(project_root / "source" / "CityData.mc")
