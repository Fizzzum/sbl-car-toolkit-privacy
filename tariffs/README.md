# Toolkit monthly tariff data
This public archive contains only publicly available aggregate tariff data. No user names, locations, logins, consumption or car data.
The publisher requests DataHub Price List (https://www.energidataservice.dk/tso-electricity/DatahubPricelist) centrally, never from each installed app.
The existing TREFOR C regional estimate is retained, not an address-verified tariff. The archive averages all actual hours in each completed Europe/Copenhagen calendar month, counts DST correctly, uses the grid, Energinet system and transmission tariffs plus ordinary electricity tax, and adds VAT once. No fixed charges.
A missing or ambiguous row leaves the existing archive unchanged. Archived months are never replaced. DataHub filters need a live source check before enabling the scheduled publisher. The initial January test is based on the official TREFOR 2027 tariff sheet and Energinet's 2027 tariff catalogue and Skattestyrelsen's 2026–27 tax rate.
- https://www.trefor.dk/globalassets/mediebibliotek-trefor/3.-elnet/filer/priser/trefor-el-net---priser-1.-januar-2027.pdf
- https://www.energinet.dk/media/y4sp1f0e/energinets-tarifkatalog-2027.pdf
- https://skat.dk/erhverv/afgifter-paa-varer-og-ydelser-punktafgifter/nyhedsbrev-afgifter/midlertidig-nedsaettelse-af-elafgiften-i-2026-og-2027

The initial staging branch verifies the January 2027 rate against the official published values before the workflow is merged. The publisher then runs during the first week of each month; once the archive is up to date it makes no DataHub requests. The app reads the archive at most once per 24 hours and retains previously verified monthly entries offline.
