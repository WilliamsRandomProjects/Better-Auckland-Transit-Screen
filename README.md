# Better Auckland Transit Screen
## Preface
This project aims to improve how real time public transport information is displayed in Auckland, especially at major transfer locations where numerous transit routes stop. Information presented on the current realtime displays is difficult to comprehend and digest, whilst not being very information dense.
As such, this project redesigns the next bus arrival screens to be more useful, listing departures by destination rather than one big long list, serving as a proof of concept.

## Requirements
This project runs on Python. It uses the requests library to get live data from Auckland Transport's API, the pandas library for data processing, and pygame for rendering the display screen. These modules will need to be installed.
Additionally, you will also need an API key to have access to Auckland Transport's live data; this should be placed in the config.ini file.

## Usage
Configuration is done via the config.ini file. 
The stop_number field defines the ID of the transit stop of which the live departures are to be displayed, this should be a 4-digit number. 
The margin field defines how long after the predicted departure time a trip will still be shown for.
The screen_size field defines the size of the pygame window. Screens narrower than 16:9 may not be able to fit all the information; screens that are 16:9 or wider are hence recommended.

The python file "departureBoard.py" is the main program. When run, a pygame window will be created, which can be exited by pressing Alt+F4. After starting, the program will take a few seconds to process GTFS data and no departures will be shown until the screen updates.

If you wish to add scrolling text at the bottom, this can be done by editing the program; this configuration is at the bottom.
