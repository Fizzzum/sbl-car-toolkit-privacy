# Toolkit monthly tariff data
This public archive contains only publicly available aggregate tariff data. No user names, locations, logins, consumption or car data.
The publisher queries ElprisAPI.dk centrally using the repository secret ELPRISAPI_KEY. DK1 and trefor-el-net select the western TREFOR C profile. The spot component is used only to check arithmetic. OK remains the energy supplier.
The existing TREFOR C regional estimate is retained, not an address-verified tariff. The archive averages all actual hours in each completed Europe/Copenhagen calendar month, counts DST correctly, uses the grid, Energinet system and transmission tariffs plus ordinary electricity tax, and adds VAT once. No fixed charges.
A missing or ambiguous row leaves the existing archive unchanged. Archived months are never replaced. The initial January test is based on the official TREFOR 2027 tariff sheet and Energinet's 2027 tariff catalogue and Skattestyrelsen's 2026–27 tax rate.
- https://www.trefor.dk/globalassets/mediebibliotek-trefor/3.-elnet/filer/priser/trefor-el-net---priser-1.-januar-2027.pdf
- https://www.energinet.dk/media/y4sp1f0e/energinets-tarifkatalog-2027.pdf
- https://skat.dk/erhverv/afgifter-paa-varer-og-ydelser-punktafgifter/nyhedsbrev-afgifter/midlertidig-nedsaettelse-af-elafgiften-i-2026-og-2027

Daily runs append up to three missing completed months starting January 2027, without requests when current. Manual verification checks the October 2026 clock change and January 2027 national tariffs against published rates. January hourly verification runs once January ends. The app caches verified entries offline.

## OK energy component

ok-west-v1.txt stores VAT-inclusive DKK/kWh from the previous-month OK El Højt Forbrug table at https://www.ok.dk/privat/produkter/el/priser (west of Storebælt, without wind premium). November 2026 was observed on 7 and 29 December at 219.29 øre/kWh. From day five, check daily until recorded. Reject ambiguous tables and repeats of the last price pending verification. Skipped months stay missing. A user can supply a missing monthly energy price locally from their bill.
