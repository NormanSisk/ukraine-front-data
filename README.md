# Ukraine front line, day by day

`ukraine-front.json` holds the front line and control areas in Ukraine for each day since December 8, 2022. A scheduled job adds the
newest day. It feeds the [Ukraine War Map](https://www.aeroplanimetry.com/ukraine-war-map.html) on AeroPlanimetry.

## Source and credit

The data is from the **Ukraine Control Map by Project Owl** ([@UAControlMap](https://x.com/UAControlMap),
[uacontrolmap.com](https://uacontrolmap.com)), taken from their
[daily backups](https://github.com/owlmaps/UAControlMapBackups) and used with their permission. Only the front line and the control
areas are kept. For any other use of the data, go to Project Owl and credit them.

## The job

`.github/workflows/update.yml` runs `update.py` twice a day. It saves nothing, and the run fails, when a daily file cannot be read,
a shape has an unknown name or color, the Russian-held area moves more than 500 km² in a day, or there has been no new backup for
more than three days. After reading the failed run, **Run workflow** with "accept" ticked saves the result anyway.

The file format is described at the top of `build_history.py`.
