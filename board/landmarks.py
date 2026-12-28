"""A landmark for each destination: which airports share it, which drawing it is, and what kind of land it stands in.

To add a city, add a line to CITIES. To add a drawing, add a function to board/drawings.py. EXTEND.md shows how.
"""
from functools import lru_cache

from . import drawings

# Airports; drawing; land (city, beach, mount or desert); city and symbol. The first line that names an airport counts.
CITIES = """
ATL PDK FTY RYY; atlanta; city; Atlanta: peach, spire tower and big wheel
JFK LGA EWR TEB SWF HPN ISP FRG NYC; liberty; city; New York: Statue of Liberty
BOS BED ORH; boston; city; Boston: cable bridge with obelisk towers
PHL TTN ILG PNE; bell; city; Philadelphia: Liberty Bell
BWI MTN; tallship; beach; Baltimore: tall ship in the harbor
DCA IAD ADW WAS; washington; city; Washington: Capitol and Washington Monument
CLT USA JQF; crown; city; Charlotte: the Queen City's crown
RDU; oak; city; Raleigh: City of Oaks
GSO INT FAY OAJ EWN PGV; pines; mount; North Carolina: tall pines
MIA OPF TMB; deco; beach; Miami: palms and Art Deco hotel
FLL; yacht; beach; Fort Lauderdale: sailing yachts and palm
PBI DJT VRB; umbrella; beach; Palm Beach: parasol and palms
MCO SFB ISM LAL; coaster; city; Orlando: roller coaster and big wheel
MLB TIX; rocket; beach; Space Coast: rocket on its pad
TPA; pirate; beach; Tampa: pirate ship
PIE SRQ RSW PGD APF; pelican; beach; Florida's Gulf Coast: pelican
VPS ECP PNS GPT BFM MOB GUF JKA; umbrella; beach; Gulf beaches: parasol and palms
JAX; liftbridge; city; Jacksonville: blue lift bridge
DAB; stockcar; beach; Daytona Beach: racing car and flag
EYW MTH; buoy; beach; Key West: southernmost buoy
TLH GNV VLD ABY DHN; liveoak; city; The Deep South: live oak with moss
BNA; guitar; city; Nashville: guitar and twin-spired tower
MEM; memphis; city; Memphis: pyramid and arched bridge
MSY BTR; steamboat; city; New Orleans: paddle steamer
LFT AEX LCH MLU SHV HUM; cypress; beach; Louisiana: cypress in the bayou
STL BLV; arch; city; St Louis: Gateway Arch
MCI MKC JLN; fountain; city; Kansas City: City of Fountains
ORD MDW PWK; chicago; city; Chicago: stepped black tower and mirror bean
RFD MLI PIA BMI CMI SPI DEC FWA SBN LAF; barn; city; The Midwest: barn and silo
DTW YIP YQG; detroit; city; Detroit: round towers and classic car
CLE CAK CGF; cleveland; city; Cleveland: glass pyramid and Terminal Tower
CMH LCK; arches; city; Columbus: street arches
DAY ILN; biplane; city; Dayton: the first airplane
CVG LUK; cincinnati; city; Cincinnati: stone suspension bridge
TOL ERI GRR MKG AZO LAN FNT MBS TVC PLN CIU ESC APN MQT CMX GRB; lakelight; beach; Great Lakes: red pier lighthouse
IND; racer; city; Indianapolis: racing car and flag
MKE; milwaukee; beach; Milwaukee: museum with white wings
MSP STP; loon; city; Minneapolis: loon on the lake
DLH RST BRD BJI HIB INL RHI CWA EAU ATW LSE IMT; canoe; mount; North Woods: canoe and pines
MSN; dome; city; Madison: State Capitol
DFW DAL ADS AFW FTW; dallas; city; Dallas: ball tower and white arch bridge
IAH HOU EFD; houston; city; Houston: Moon rocket
AUS; austin; city; Austin: Capitol and bats
SAT; alamo; desert; San Antonio: the Alamo
CRP HRL BRO MFE; pelican; beach; South Texas coast: pelican
ELP LBB AMA MAF ABI SJT LRD BIF GRK ACT CLL TYR VCT BPT LAW; boot; desert; Texas: cowboy boot and windmill
OKC TUL SWO HOB; derrick; city; Oklahoma: oil derrick
DEN BJC APA; denver; mount; Denver: rounded tower before the Rockies
COS; redrocks; mount; Colorado Springs: Garden of the Gods
ASE EGE HDN SUN MTJ GUC TEX; gondola; mount; Ski country: cable car
SLC PVU OGD; saltlake; mount; Salt Lake City: temple with six spires before the Wasatch Range
CNY; delicate; desert; Moab: Delicate Arch
SGU CDC GJT DRO FLG PRC IQQ ANF; mesa; desert; Canyon country: red buttes
PHX AZA SDL IWA YUM; saguaro; desert; Phoenix: saguaro and Camelback Mountain
TUS; mission; desert; Tucson: white mission
LAS VGT IFP; vegas; desert; Las Vegas: neon sign, tower and dice
RNO EKO; slots; mount; Reno: lucky sevens
LAX BUR ONT LGB SNA VNY SBD RIV; hollywood; mount; Los Angeles: film camera, star, palms and searchlights
SAN CLD MYF; coronado; beach; San Diego: red-roofed beach hotel
TIJ; tijuana; city; Tijuana: guitar and hat
SFO OAK STS CCR HWD; goldengate; beach; San Francisco: Golden Gate Bridge
SJC NUQ; chip; mount; San Jose: computer chip
SMF; sacramento; city; Sacramento: golden lift bridge
FAT BFL VIS MCE SCK MOD SUU; orange; mount; Central Valley: orange grove
SBA SBP SMX; mission; beach; Santa Barbara: mission towers
MRY; montereycypress; beach; Monterey: lone cypress
PSP; windfarm; desert; Palm Springs: palms and wind turbines
ACV CEC OTH; redwoods; mount; Redwood coast: giant trees
PDX HIO; portland; mount; Portland: Mount Hood and Gothic bridge
EUG RDM MFR LMT CIC RDD; pines; mount; Oregon: tall firs
SEA PAE BFI RNT; seattle; mount; Seattle: Space Needle and Mount Rainier
BLI YYJ; orca; beach; Salish Sea: orca
GEG PSC BOI IDA PIH TWF LWS BIH; lodge; mount; The Northwest: log cabin and firs
BIL BZN MSO GTF HLN GPI FCA BTM; bison; mount; Montana: bison
JAC COD; antlers; mount; Jackson: elk antler arch
RAP CPR GCC SHR RIW LAR CYS PIR BIS MOT DIK ISN XWA FAR GFK FSD ABR ATY JMS DVL; bison; desert; The Great Plains: bison
OMA LNK GRI EAR LBF SUX; locomotive; city; Omaha: steam locomotive
DSM; goldendome; city; Des Moines: golden dome
CID ALO DBQ MCW FOD; barn; city; Iowa: barn and silo
ICT SLN GCK DDC HYS LBL MHK IAB; windpump; desert; Kansas: wheat and windpump
SGF XNA COU; ozarks; mount; The Ozarks: old mill
LIT; sixbridge; city; Little Rock: river bridges
ANC EDF FAI BET SCC OTZ BRW AKN DLG RDB; moose; mount; Alaska: moose
JNU KTN SIT ADQ; whale; mount; Alaska's coast: humpback whale
HNL; diamondhead; beach; Honolulu: Diamond Head, palms and surfboard
OGG LNY MKK; whale; beach; Maui: humpback whale
KOA ITO; volcano; beach; Hawaii: volcano
LIH; napali; beach; Kauai: green cliffs and waterfall
ABQ; balloons; desert; Albuquerque: hot-air balloons
SAF ROW; pueblo; desert; Santa Fe: adobe pueblo
PIT LBE; pittsburgh; city; Pittsburgh: yellow bridges and glass castle
AVP ABE MDT LNS SCE JST AOO DUJ BFD MGW CKB PKB; coveredbridge; mount; Pennsylvania: covered bridge
BUF IAG; niagara; mount; Buffalo and Niagara: the falls
ROC SYR ALB ITH ELM BGM JHW ART OGS PBG; whitechurch; mount; Upstate New York: white church
BDL HVN PSM MHT BTV; whitechurch; mount; New England: white church
PVD; anchor; beach; Providence: anchor and sails
PWM BGR ACK MVY HYA RKD BHB; lighthouse; beach; New England coast: lighthouse
RIC CHO LYH SHD; monticello; city; Virginia: domed house with columns
ORF PHF NGU LFI; battleship; beach; Norfolk: navy ship
SBY DOV WRI; lighthouse; beach; Mid-Atlantic coast: lighthouse
ACY; pier; beach; Atlantic City: pier and big wheel
MYR; pier; beach; Myrtle Beach: pier and big wheel
SDF; twinspires; city; Louisville: twin spires
LEX; horse; mount; Lexington: thoroughbred
EVV PAH; steamboat; city; Ohio River: paddle steamer
TYS; sunsphere; mount; Knoxville: Sunsphere
CHA; locomotive; mount; Chattanooga: steam locomotive
TRI AVL CRW LWB HGR HTS; cabin; mount; Blue Ridge: cabin in the mountains
ROA; millstar; mount; Roanoke: star on the mountain
GSP GMU; falls; mount; Greenville: waterfall and footbridge
CAE FLO; palmetto; city; Columbia, SC: palmetto and crescent
CHS; ravenel; beach; Charleston: diamond-tower bridge
SAV BQK HHH; liveoak; beach; Savannah: live oak with moss
ILM; battleship; beach; Wilmington: battleship
AGS CSG MCN; golf; mount; Augusta: golf flag and pines
BHM MSL; ironworks; city; Birmingham: iron furnace
HSV; rocket; city; Huntsville: rocket
MGM JAN MEI GLH GTR PIB MKL; columns; city; Montgomery and Jackson: house with columns
YYZ YTZ YHM YKF; toronto; city; Toronto: CN Tower
YUL YMX; montreal; city; Montreal: glass sphere
YOW; ottawa; city; Ottawa: Peace Tower
YQB; frontenac; city; Quebec: castle hotel
YVR YXX YLW; vancouver; mount; Vancouver: white sails before the mountains
YYC; calgary; city; Calgary: tower and cowboy hat
YEG YWG YXE YQR; grain; desert; The Prairies: grain elevator
YHZ YQM YYT YQX YYR YSJ YDF; lighthouse; beach; Atlantic Canada: lighthouse
YXU; barn; city; Ontario: barn and silo
MEX NLU; angel; city; Mexico City: winged column
CUN CZM TQO MID BZE; mayan; beach; Cancun: Maya pyramid and palms
GDL ZCL AGU BJX QRO SLP MLM UPN PBC TLC; twospires; city; Central Mexico: cathedral with two spires
MTY SLW TRC; saddle; mount; Monterrey: Saddle Mountain
SJD CSW LAP; landsend; beach; Los Cabos: rock arch at Land's End
PVR ZIH ACA MZT HUX ZLO PXM; vallarta; beach; Mexico's Pacific: crowned church and palm
OAX CWB CNF POA; twospires; mount; Oaxaca and southern Brazil: cathedral with two spires
CUU HMO DGO; saguaro; desert; Northern Mexico: saguaro
VER TAM CME VSA; vallarta; beach; Gulf of Mexico: church and palm
SJU BQN PSE; garita; beach; San Juan: fortress sentry box
STT STX EIS VIJ; yacht; beach; Virgin Islands: sailing yachts
NAS FPO MHH TCB; flamingo; beach; Bahamas: flamingo
ELH GGT BIM PLS GCM CYB; turtle; beach; Bahamas and Cayman: sea turtle
MBJ KIN OCJ; jamaica; mount; Jamaica: waterfall and palms
PUJ POP SDQ STI LRM; hut; beach; Dominican Republic: thatched hut and palms
HAV VRA SNU HOG CMW CFG SCU NBW; havana; city; Havana: classic car and dome
PAP CAP; hut; beach; Haiti: thatched hut and palms
SXM SBH AXA PTP FDF SKB DOM GND SVD; yacht; beach; Leeward and Windward Islands: sailing yachts
AUA BON; dividivi; beach; Aruba: windswept tree
CUR; gables; beach; Curacao: colorful gables
BDA; bermuda; beach; Bermuda: white-roofed house and lighthouse
BGI ANU; sugarmill; beach; Barbados and Antigua: sugar mill
UVF SLU; pitons; beach; St Lucia: the Pitons
POS TAB GEO PBM; steeldrum; beach; Trinidad: steel drum
GUA; antigua; mount; Guatemala: yellow arch and volcano
SAL MGA; volcano; beach; El Salvador and Nicaragua: volcano
SAP TGU RTB XPL; mayan; mount; Honduras: Maya pyramid
SJO LIR; toucan; mount; Costa Rica: toucan and volcano
PTY PAC; panama; beach; Panama: ship in the canal
BOG; monserrate; mount; Bogota: white church on the mountain
MDE CLO; cablecars; mount; Medellin: cable cars over the hills
CTG BAQ; cartagena; beach; Cartagena: clock tower gate
UIO; equator; mount; Quito: equator monument
GYE; lighthouse; beach; Guayaquil: lighthouse
LIM CUZ; machu; mount; Peru: Machu Picchu and llama
SCL; santiago; mount; Santiago: glass tower before the Andes
EZE AEP TUC; obelisk; city; Buenos Aires: the Obelisk
GRU CGH VCP; saopaulo; city; Sao Paulo: X-shaped cable bridge
GIG SDU CFB; rio; beach; Rio de Janeiro: Sugarloaf and cable car
BSB; brasilia; city; Brasilia: crown cathedral
REC FOR SSA VIX; yacht; beach; Brazil's coast: sails and palm
MAO BEL IQT; toucan; beach; The Amazon: toucan
MVD ASU AGT; obelisk; city; River Plate: obelisk
CCS VLN MAR; cablecars; mount; Venezuela: cable cars over the hills
VVI LPB; machu; mount; Bolivia: ruins and llama
LHR LGW STN LTN LCY SEN; bigben; city; London: Big Ben and big wheel
MAN LPL LBA EMA BHX; mill; city; Manchester: brick mill chimneys
EDI; edinburgh; mount; Edinburgh: castle on the rock
GLA PIK; crane; city; Glasgow: shipyard crane
NCL BRS; clifton; mount; Bristol and Newcastle: suspension bridge
BFS BHD; crane; city; Belfast: shipyard crane
DUB; harp; city; Dublin: harp bridge
SNN ORK NOC; tower; mount; Ireland's west: round tower and castle
CDG ORY LBG BVA; eiffel; city; Paris: Eiffel Tower
NCE MRS WLG; yacht; beach; The Riviera: sailing yachts
LYS TLS BOD RMS; vineyard; mount; Southern France: castle and vines
AMS RTM MST EIN; amsterdam; city; Amsterdam: canal houses and windmill
BRU LGG OST CRL LUX LEJ TLL RIX BLQ; brussels; city; Brussels and nearby: town hall spire
FRA HHN; frankfurt; city; Frankfurt: bank towers and stepped gables
MUC NUE; munich; mount; Munich: twin onion domes and Alps
BER TXL; berlin; city; Berlin: gate and TV tower
CGN; cologne; city; Cologne: cathedral with two spires
STR DUS; tvtower; mount; Stuttgart: TV tower
HAM; tallship; beach; Hamburg: tall ship
ZRH BSL TRN; matterhorn; mount; Zurich and the Alps: Matterhorn
GVA; jetdeau; mount; Geneva: the great water jet
VIE; riesenrad; city; Vienna: old big wheel
PRG; prague; city; Prague: bridge tower
BUD; parliament; city; Budapest: Parliament
WAW; warsaw; city; Warsaw: Palace of Culture
KRK RZE; fortress; city; Krakow: castle
CPH BLL; nyhavn; city; Copenhagen: harbor houses and twisted spire
ARN; stockholm; city; Stockholm: City Hall and three crowns
GOT; crane; city; Gothenburg: shipyard crane
OSL SVG BGO; viking; mount; Oslo: Viking ship in the fjord
HEL; helsinki; beach; Helsinki: white cathedral
KEF RKV; reykjavik; mount; Reykjavik: stepped church and northern lights
MAD ZAZ; madrid; city; Madrid: triumphal gate
BCN; sagrada; city; Barcelona: Sagrada Familia
PMI AGP VLC ALC IBZ TFS LPA FAO; spanishmill; beach; Spain's coast: white windmill and palm
LIS; lisbon; city; Lisbon: yellow tram on the hill
OPO; porto; city; Porto: iron arch bridge
PDL TER FNC; azores; beach; Atlantic islands: volcano
SID RAI; volcano; beach; Cape Verde: volcano
FCO CIA; colosseum; city; Rome: Colosseum
MXP LIN BGY; milan; city; Milan: cathedral of spires
VCE; venice; beach; Venice: gondola and bell tower
FLR; florence; city; Florence: red dome
PSA; pisa; city; Pisa: leaning tower
NAP CTA; volcano; beach; Naples and Sicily: Vesuvius and Etna
TAR BRI PMO; lighthouse; beach; Southern Italy's coast: lighthouse
ATH SKG; parthenon; mount; Athens: Parthenon
JTR JMK HER RHO; santorini; beach; Greek islands: blue domes
IST SAW ISL ESB UAB AYT; istanbul; city; Istanbul: dome and minarets
DBV SPU MLA; fortress; beach; The Adriatic: fortress on the sea
BEG OTP SOF; fortress; city; The Balkans: fortress
SVO DME VKO LED AER KHV; onion; city; Moscow: colorful onion domes
KBP; goldonion; city; Kyiv: golden domes
TLV; telaviv; beach; Tel Aviv: round, square and triangular towers
AMM; petra; desert; Jordan: Petra
CAI HRG SSH; pyramids; desert; Cairo: pyramids and camel
DXB DWC SHJ; dubai; desert; Dubai: tallest tower and sail hotel
AUH; mosque; desert; Abu Dhabi: white mosque
DOH BAH; dhow; beach; Doha: dhow and pearl
RUH; riyadh; desert; Riyadh: tower with an opening
JED MED; mosque; beach; Jeddah: white mosque
KWI; kuwait; beach; Kuwait: water towers
MCT; fortress; desert; Muscat: fortress
BEY; landsend; beach; Beirut: rock arch in the sea
GYD; flames; beach; Baku: flame towers
TAS ALA BSZ KBL OAI ASB; registan; desert; Central Asia: tiled gate
JNB; elephant; desert; Johannesburg: elephant and acacia
CPT; tablemountain; beach; Cape Town: Table Mountain
NBO JRO DAR; giraffe; desert; Nairobi: giraffe and acacia
ADD EBB KGL; lion; desert; Addis Ababa: lion and acacia
LOS; lagos; beach; Lagos: cable bridge
ACC; blackstar; city; Accra: Black Star arch
DKR DSS LFW ROB ABJ BJL; baobab; desert; West Africa: baobab
CMN RBA; minaret; beach; Casablanca: minaret by the sea
RAK FEZ TUN ALG; minaretpalm; desert; Marrakesh: minaret and palms
SEZ MRU ZNZ; hut; beach; Indian Ocean: thatched hut and palms
HND NRT OKO; tokyo; city; Tokyo: red tower and Mount Fuji
KIX ITM UKB NGO FUK KMQ; castle; city; Osaka: castle
CTS; snowman; mount; Sapporo: snowman
OKA DNA; torii; beach; Okinawa: red gate and sea
ICN GMP OSN; seoul; mount; Seoul: palace gate and hilltop tower
PEK PKX; temple; city; Beijing: Temple of Heaven
INC; greatwall; mount; Ningxia: Great Wall
PVG SHA; shanghai; city; Shanghai: tower of pearls
HKG MFM; junk; city; Hong Kong: red-sailed junk
CAN; canton; city; Guangzhou: twisted tower
CTU CKG; panda; mount; Chengdu: panda and bamboo
CSX EHU WUH SHE TNA TAO XIY CGO TSN SZX HGH NKG WUX NGB HFE; pagoda; city; China's cities: pagoda
XMN FOC; pagoda; beach; Fujian: pagoda
TPE TSA; taipei; mount; Taipei: Taipei 101
MNL CEB CRK SUB; volcano; beach; Philippines and Java: volcano
SIN; singapore; city; Singapore: three towers with a ship on top
BKK DMK HKT CNX; watarun; city; Bangkok: temple spires
KUL; petronas; city; Kuala Lumpur: twin towers
CGK; monas; city; Jakarta: column with a flame
DPS; bali; beach; Bali: split temple gate
SGN DAD; conicalhat; beach; Ho Chi Minh City: boat and conical hat
HAN KHH RMQ PUS PEN; pagoda; city; Hanoi and others in Asia: pagoda
RGN PNH REP; watarun; mount; Southeast Asia: temple spires
DEL; indiagate; city; Delhi: India Gate
BOM; gateway; beach; Mumbai: Gateway of India
AGR JAI; tajmahal; desert; Agra: Taj Mahal
BLR MAA HYD COK; gopuram; city; Southern India: temple tower
CCU; howrah; city; Kolkata: steel bridge
CMB MLE; stupa; beach; Sri Lanka: white stupa and palm
KTM; everest; mount; Kathmandu: Himalaya and prayer flags
KHI LHE ISB DAC ABV; mosque; city; Pakistan and others: white mosque
SYD; sydney; beach; Sydney: Opera House and Harbour Bridge
MEL ADL; tram; city; Melbourne: tram
BNE OOL CNS; kangaroo; desert; Queensland: kangaroo
PER DRW ASP; kangaroo; desert; Australia: kangaroo
AKL; auckland; beach; Auckland: Sky Tower and sails
CHC ZQN; sheep; mount; New Zealand's south: sheep and peaks
NAN SUV APW PPG; hut; beach; South Pacific: thatched hut and palms
PPT BOB RAR; bora; beach; Tahiti: huts over the lagoon
GUM SPN MAJ KWA PNI TKK KSA ROR; outrigger; beach; Micronesia: outrigger canoe
"""


# Cities without a landmark of their own get a plain skyline, by size. LARGE: about 2 million people and more around the city. MEDIUM: from about 300,000.
# Every other airport stands for a small town. A line in CITIES always comes first.
LARGE = set("""THR IKA BGW DLC KMG URC KWE NNG HRB SJW TYN ZGC LHW KHN HAK WNZ LAD FIH KRT ALY HBE AMD PNQ LKO STV IDR NAG KAN PEW LYP MUX MHD IFN PLU ADB PRY HLA DLA NSI KMS HRE LUN BHZ DAM ALP
CGQ SWA TAE DUR MPM CJB VTZ PAT""".split())
MEDIUM = set("""ULN PLZ BUQ WDH GBE LLW TNR NDJ OUA NIM BKO CKY LBV BZV PNR ASM HGA MGQ JUB TIP BEN NKC FNA LPY SAH ADE EBL BSR NJF TBZ SYZ AWZ KER DHA DMM TIF AQJ TBS EVN KUT FRU DYU NQZ TSE MSQ
KIV RMO LWO ODS HRK IEV DNK OZH SVX KZN UFA ROV KUF GOJ CEK OMS OVB KJA VOG KRR AAQ MRV PEE VVO IKT SIP KGD POZ WRO GDN KTW LCJ LUZ BTS KSC LJU ZAG SKP TIA TGD SJJ PRN CLJ TSR IAS
VAR BOJ DRS HAJ BRE SVQ GRX BIO SCQ LCG OVD SDR RJK GOA VRN CAG AOI LIL NTE RNS SXB MPL BES NWI EXT SOU ABZ INV CWL TRD AAR AAL TMP TKU OUL MMX LNZ GRZ SZG VNO KUN DSA MME HUY ADA
GZT ASR KYA SZF TZX DIY VAN IXC BBI GAU BHO TRV VNS RPR IXR IXM IXE IXB SXR ATQ BDQ RAJ UDR UPG PLM PKU PDG BDJ BPN PNK MDC JOG SRG SOC KNO BTH LOP DJJ JHB BKI KCH IPH KUA VTE HPH
VII DLI CXR NHA DVO ILO BCD ZAM KWJ CJJ HIJ SDJ OKJ KMJ KOJ MYJ TAK NGS OIT KMI KCZ AOJ AKJ HKD NRA HET YNT JJN ZUH KWL LJG SYX BAV XNN NTL CBR HBA MCY TSV DUD HLZ MTR BGA PEI CUC
SMR IBE NVA AXM ROS COR MDZ SLA NQN MDQ BHI GYN CGB CGR NAT MCZ JPA AJU THE SLZ BPS LDB MGF JOI UDI RAO PMW CBB SRE AQP TRU PIU CIX CCP PMC PUQ CJC ARI BLA PZO BRM CUL MXL PHC ENU
QOW ILR JOS MBA KIS MWZ HGE BUJ BJM FBM GOM BKY VFA BUX KGE ELS GRJ MBX CIT NLA BFN HUI UIH PKZ LPQ MDL NYT""".split())
VARIANTS = 3   # of each size: large1, large2 and large3 in board/drawings.py


def read(table):
    """{airport: (drawing, land)} and [(airports, drawing, land, city, symbol)]."""
    codes, rows = {}, []
    for line in table.strip().splitlines():
        airports, drawing, land, words = (part.strip() for part in line.split(";"))
        city, _, symbol = words.partition(": ")
        rows.append((airports.split(), drawing, land, city, symbol))
        for code in airports.split():
            codes.setdefault(code, (drawing, land))
    return codes, rows


AIRPORTS, ROWS = read(CITIES)


def find(place):
    """(drawing, land) for one end of a route, or None without one. land is None where the lay of the land decides (setting_for() in board/poster.py).
    Some routes hold the four-letter code of a small American airport."""
    code = (place or {}).get("code") or ""
    if not code:
        return None
    found = AIRPORTS.get(code) or (AIRPORTS.get(code[1:]) if len(code) == 4 and code[0] == "K" else None)
    if found:
        return found
    size = "large" if code in LARGE else "medium" if code in MEDIUM else "small"
    return f"{size}{sum(map(ord, code)) % VARIANTS + 1}", "city" if size == "large" else None


@lru_cache(maxsize=32)
def shapes(name):
    """The shapes of a drawing with its middle at 0, how wide it is and how tall."""
    a = drawings.Art()
    getattr(drawings, name)(a)
    xs = [x for _, pts, _ in a.shapes for x, _ in pts]
    mid = (min(xs) + max(xs)) / 2
    return [(r, [(x - mid, y) for x, y in pts], w) for r, pts, w in a.shapes], max(xs) - min(xs), max(y for _, pts, _ in a.shapes for _, y in pts)
