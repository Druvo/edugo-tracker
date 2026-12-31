"""One spelling for each country, so "UK", "uk" and "United Kingdom" are the same place."""
from __future__ import annotations

_NAMES = """Afghanistan;Albania;Algeria;Andorra;Angola;Antigua and Barbuda;Argentina;Armenia;Australia;Austria;Azerbaijan;
Bahamas;Bahrain;Bangladesh;Barbados;Belarus;Belgium;Belize;Benin;Bhutan;Bolivia;Bosnia and Herzegovina;Botswana;Brazil;
Brunei;Bulgaria;Burkina Faso;Burundi;Cabo Verde;Cambodia;Cameroon;Canada;Central African Republic;Chad;Chile;China;
Colombia;Comoros;Congo;Congo (DRC);Costa Rica;Cote d'Ivoire;Croatia;Cuba;Cyprus;Czechia;Denmark;Djibouti;Dominica;
Dominican Republic;Ecuador;Egypt;El Salvador;Equatorial Guinea;Eritrea;Estonia;Eswatini;Ethiopia;Fiji;Finland;France;
Gabon;Gambia;Georgia;Germany;Ghana;Greece;Grenada;Guatemala;Guinea;Guinea-Bissau;Guyana;Haiti;Honduras;Hong Kong;
Hungary;Iceland;India;Indonesia;Iran;Iraq;Ireland;Israel;Italy;Jamaica;Japan;Jordan;Kazakhstan;Kenya;Kiribati;Kosovo;
Kuwait;Kyrgyzstan;Laos;Latvia;Lebanon;Lesotho;Liberia;Libya;Liechtenstein;Lithuania;Luxembourg;Macao;Madagascar;Malawi;
Malaysia;Maldives;Mali;Malta;Marshall Islands;Mauritania;Mauritius;Mexico;Micronesia;Moldova;Monaco;Mongolia;
Montenegro;Morocco;Mozambique;Myanmar;Namibia;Nauru;Nepal;Netherlands;New Zealand;Nicaragua;Niger;Nigeria;North Korea;
North Macedonia;Norway;Oman;Pakistan;Palau;Palestine;Panama;Papua New Guinea;Paraguay;Peru;Philippines;Poland;Portugal;
Qatar;Romania;Russia;Rwanda;Saint Kitts and Nevis;Saint Lucia;Saint Vincent and the Grenadines;Samoa;San Marino;
Sao Tome and Principe;Saudi Arabia;Senegal;Serbia;Seychelles;Sierra Leone;Singapore;Slovakia;Slovenia;Solomon Islands;
Somalia;South Africa;South Korea;South Sudan;Spain;Sri Lanka;Sudan;Suriname;Sweden;Switzerland;Syria;Taiwan;Tajikistan;
Tanzania;Thailand;Timor-Leste;Togo;Tonga;Trinidad and Tobago;Tunisia;Turkiye;Turkmenistan;Tuvalu;Uganda;Ukraine;
United Arab Emirates;United Kingdom;United States;Uruguay;Uzbekistan;Vanuatu;Vatican City;Venezuela;Vietnam;Yemen;
Zambia;Zimbabwe"""
COUNTRIES = [name.strip() for name in _NAMES.replace("\n", "").split(";") if name.strip()]
# "Europe" is not a country; scholarships that span several use it.
PLACES = COUNTRIES + ["Europe"]
ALIASES = {
    "uk": "United Kingdom", "u.k.": "United Kingdom", "great britain": "United Kingdom", "britain": "United Kingdom",
    "england": "United Kingdom", "scotland": "United Kingdom", "wales": "United Kingdom",
    "usa": "United States", "u.s.a.": "United States", "us": "United States", "u.s.": "United States",
    "america": "United States", "united states of america": "United States",
    "turkey": "Turkiye", "türkiye": "Turkiye", "korea": "South Korea", "republic of korea": "South Korea",
    "uae": "United Arab Emirates", "holland": "Netherlands", "the netherlands": "Netherlands",
    "czech republic": "Czechia", "ivory coast": "Cote d'Ivoire", "burma": "Myanmar", "russian federation": "Russia",
}
# Where students most often apply, offered first as targets.
STUDY = ["Australia", "Austria", "Belgium", "Canada", "China", "Czechia", "Denmark", "Finland", "France", "Germany",
         "Hong Kong", "Hungary", "India", "Ireland", "Italy", "Japan", "Malaysia", "Netherlands", "New Zealand",
         "Norway", "Poland", "Portugal", "Singapore", "South Korea", "Spain", "Sweden", "Switzerland", "Taiwan",
         "Turkiye", "United Arab Emirates", "United Kingdom", "United States"]
_BY_LOWER = {name.lower(): name for name in PLACES}


def canonical(text: str) -> str:
    """The standard name for a country, or the text as typed (trimmed) when it is not one we know."""
    typed = (text or "").strip()
    return ALIASES.get(typed.lower()) or _BY_LOWER.get(typed.lower()) or typed


def names(text: str) -> list[str]:
    """A comma, semicolon or slash separated list, as standard names."""
    parts = (text or "").replace(";", ",").replace("/", ",").split(",")
    return list(dict.fromkeys(canonical(p) for p in parts if p.strip()))
