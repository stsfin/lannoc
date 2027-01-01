# Speed and response tests in your own network

Measure how fast the network is between the Z9 server and another computer, and how quickly every device on the map answers.

## Where in the UI

*Stats → iPerf3 LAN Throughput & Mesh Latency Matrix*

## Speed with iPerf3

1. Install `iperf3` on the computer that runs Z9 and on the computer you want to test.
2. Start it on the other computer with `iperf3 -s`.
3. Enter the address of that computer in the card and click **Run iPerf3**. The port is 5201 unless you change it.

- Z9 measures for 5 seconds in each direction, one after the other. ⬇ is towards the Z9 server and ⬆ is away from it.
- The figures are what arrived, not what was sent.
- **Without `iperf3` on the Z9 server** there is no speed test, and the card says that it is missing.

## Response time of all devices

**Run Mesh Ping Matrix** asks every device on the map that has an IP address three times. It shows the average time, the jitter and how many answers were lost.

- A device that doesn't answer pings is asked with a TCP connection to port 443, 80, 53 or 22 instead.
- At most 64 devices are measured. If the map has more, the card says how many were measured.
- The test measures from the Z9 server to each device, not between the devices.

## Rights and data

- Both tests need an administrator, or an API token with the right to scan.
- The results are shown only in the page. They aren't saved.

## Program files

- `modules/map/z9_iperf3.py`: A speed test to a device with iperf3
- `modules/map/z9_ping_matrix.py`: Response time, jitter and loss: one way to measure, for every card that shows them
- `modules/map/z9_latency.py`: Response time and loss of each device over time
