# Data-center load profile

`frontier_2023-07-12_hourly.csv` is a derived 24-hour profile from the measured
Frontier HPC & Facility Data workbook. The source contains 10-minute total
facility power readings. Each value in this file is the arithmetic mean of the
six source readings in that hour on July 12, 2023. The normalized column divides
each hourly mean by that day's maximum hourly mean.

Source: D. Grant et al., *Frontier HPC & Facility Data*, version 4,
<https://doi.org/10.6084/m9.figshare.24391240.v4>.

Documentation: <https://doi.org/10.1038/s41597-024-03913-w>.

License: Creative Commons Attribution 4.0. The source authors and dataset must
remain attributed when this derived profile is redistributed.

This profile supplies a measured daily shape. Scaling it to 75, 150, or 300 MW
creates a hypothetical facility and must not be described as Frontier's actual
size. The timestamps are used only to preserve the source-day ordering; the
Texas2k study is an illustrative, nonhistorical simulation.
