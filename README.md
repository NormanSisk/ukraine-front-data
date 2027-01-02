# Ukraine front line and strikes, day by day

`ukraine-front.json` holds the front line and control areas in Ukraine for each day since December 8, 2022. A scheduled job adds the
newest day. It feeds the [Ukraine War Map](https://www.aeroplanimetry.com/ukraine-war-map.html) on AeroPlanimetry.

## Source and credit

The data is from the **Ukraine Control Map by Project Owl** ([@UAControlMap](https://x.com/UAControlMap),
[uacontrolmap.com](https://uacontrolmap.com)), taken from their
[daily backups](https://github.com/owlmaps/UAControlMapBackups) and used with their permission. Only the front line and the control
areas are kept. For any other use of the data, go to Project Owl and credit them.

## The page's figures

`ukraine-summary.json` holds the war page's figures, worked out from `ukraine-front.json` by `figures.py`: Russian-held area at
each year end, the net change month by month, and the day each listed town changed hands. The page reads it when it is opened. The
same credit applies: the figures are measured from Project Owl's map.

## Strikes in Russia

`ukraine-strikes.json` lists the targets in Russia that Ukraine reports having struck since April 2022. It feeds the same map page.

Source: [ArmyInform](https://armyinform.com.ua/en/ukrainian-strikes-map/), the news agency of the Ministry of Defence of Ukraine,
[Ukrainian Strikes Map](https://armyinform.com.ua/en/ukrainian-strikes-map/), licensed
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes: photos left out, reformatted, and a few points that did not match
their town moved. These are one side's reports, not independently verified, and not a complete list. Anyone using the list must
credit ArmyInform with a direct link.

## The job

`.github/workflows/update.yml` runs `update.py` twice a day. It saves nothing, and the run fails, when a daily file cannot be read,
a shape has an unknown name or color, the Russian-held area moves more than 200 km² in a day, or there has been no new backup for
more than three days. After reading the failed run, **Run workflow** with "accept" ticked saves the result anyway.

The file format is described at the top of `build_history.py`.

A second job runs `strikes_update.py`. It saves nothing, and the run fails, when ArmyInform refuses the request, the page has changed,
the new list is shorter or older than the last one, or no strike has been added for three weeks.
