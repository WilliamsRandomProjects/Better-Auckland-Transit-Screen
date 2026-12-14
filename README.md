# Better Auckland Transit Screen
## Preface
This project aims to improve how real time public transport information is displayed in Auckland, especially at major transfer locations where numerous transit routes stop. Information presented on the current realtime displays is difficult to comprehend and digest, whilst not being very information dense.
As such, this project redesigns the next bus arrival screens to be more useful, listing departures by destination rather than one big long list, serving as a proof of concept.

![Image of new display screen layout](description_images/DepartureBoardDemo.PNG)

## Requirements
This project runs on Python. It uses the requests library to get live data from Auckland Transport's API, the pandas library for data processing, and pygame for rendering the display screen. These modules will need to be installed.
Additionally, you will also need an API key to have access to Auckland Transport's live data; this should be placed in the config.ini file.
You must also have an up-to-date copy of AT's GTFS files; place these in the main folder. You will need to download these yourself from the AT developer portal.
You also need to install the "Gotham Narrow" typeface; this is Auckland Transport's brand font and is used by the python application.

## Usage
Configuration is done via the config.ini file. 
The stop_number field defines the ID of the transit stop of which the live departures are to be displayed, this should be a 4-digit number. 
The margin field defines how long after the predicted departure time a trip will still be shown for.
The screen_size field defines the size of the pygame window. Screens narrower than 16:9 may not be able to fit all the information; screens that are 16:9 or wider are hence recommended. Input as two numbers separated by a comma.

The python file "departureBoard.py" is the main program. When run, a pygame window will be created, which can be exited by pressing Alt+F4. After starting, the program will take a few seconds to process GTFS data and no departures will be shown until the screen updates. By default, the data updates every 30 seconds, but if the departures extend across multiple pages, the page will change every 15 seconds.
There are new variants- departureBoard2.py with a revised layout designed to be more user-friendly and intuitive, and MultiDepartureBoard1a.py, a concept layout for major interchange stations.
![Revised single stop layout](description_images/newversiondemo.PNG)
![Interchange station layout with two columns of destinations](description_images/multideparturedemo.PNG)

Both versions of the single stop departure screens take the stop number from the configuration file. By default, it will reference Stop 7036, Fanshawe St/Victoria Park. The Multi Departure Board's stops are set inside the python script by modifying the RTStops and LocalStops dictionaries with stop number and stop name pairs.

If you wish to add scrolling text at the bottom, this can be done by editing the program; this configuration is at the bottom. Configuration of the text, as well as the background colour is allowed. By default, the screen simply shows the stop number alongside the stop name at the bottom.
![Image of display screen with scrolling text](description_images/DepartureBoardDemo2.PNG)
