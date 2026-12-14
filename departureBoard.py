import datetime
from time import sleep
import requests
import json
import configparser
import os
import csv
import pandas as pd
import pygame
from math import ceil
import threading
# Configure here
StopNum = "7036" # Default Stop number
margin = 30 # How old can trips be before they are discarded- this is a default
maxtime = 7200 # how long before departure time do trips appear on screen in seconds- default is 2 hours (7200 seconds)

GTFS_FOLDER = os.getcwd()
CONFIG_FILE = os.path.join(GTFS_FOLDER, "config.ini")

config = configparser.ConfigParser()
config.read(CONFIG_FILE)

API_KEY = config.get("Settings", "API_KEY", fallback=None)
BASE_URL = "https://api.at.govt.nz/realtime/legacy/"
StopNum = config.get("Settings", "STOP_NUMBER", fallback=StopNum)
margin = int(config.get("Settings", "MARGIN", fallback=30))

routes = {}
stops = {}
stopData = pd.DataFrame()
trips = pd.DataFrame()
calendar = pd.DataFrame()
calendardates = pd.DataFrame()

todaysTrips = {}
listofdfs = []

dayOverride = None # Override for unusual holiday services. Set to None for normal, otherwise 0-6 for Mon-Sun


def LoadGTFS():
    global trips
    global stopData
    global calendar
    global calendardates
    print("Loading Static GTFS")
    try:
        with open(os.path.join(GTFS_FOLDER, "routes.txt"), newline='', encoding='utf-8') as csvfile: # Only using this to convert between route ID and route number
            reader = csv.DictReader(csvfile)
            for row in reader:
                routes[row["route_id"]] = row["route_short_name"]
    except Exception as e:
        print("Error loading routes.txt:", e)

    try:
        with open(os.path.join(GTFS_FOLDER, "stops.txt"), newline='', encoding='utf-8') as csvfile: # Only using this to convert between displayed stop numbers and stop IDs, as well as display stop names
            reader = csv.DictReader(csvfile)
            for row in reader:
                stops[row["stop_code"]] = {"stop_id": row["stop_id"], "stop_name": row["stop_name"]}
    except Exception as e:
        print("Error loading stops.txt:", e)

    try:
        trips = pd.read_csv(os.path.join(GTFS_FOLDER, "trips.txt"), usecols=["trip_id", "service_id", "route_id"])    
        #trips["service_id"]=trips["service_id"].replace(r'-\d+$', "", regex=True) # remove the -(number) suffix on the end of the service ids   (NO LONGER NEEDED as new service ID logic introduced)
        #print(trips.head(20)) 
    except Exception as e:
        print("Error loading trips.txt:", e)

    try:
        stopData = pd.read_csv(os.path.join(GTFS_FOLDER, "stop_times.txt"), usecols=["trip_id", "departure_time", "stop_id", "stop_headsign", "stop_sequence", "pickup_type"]) 
        #print(stopData.head(20))          
    except Exception as e:
        print("Error loading stop_times.txt:", e)

    try:
        calendar = pd.read_csv(os.path.join(GTFS_FOLDER, "calendar.txt")) 
        #print(stopData.head(20))          
    except Exception as e:
        print("Error loading calendar.txt:", e)
    
    try:
        calendardates = pd.read_csv(os.path.join(GTFS_FOLDER, "calendar_dates.txt")) 
        #print(stopData.head(20))          
    except Exception as e:
        print("Error loading calendar_dates.txt:", e)

def CreateTodaysTrips():
    global CombinedTripList
    print("Creating Trips Running Today")
    if dayOverride in range(0,7):
        dayofWeek=dayOverride
    else:
        dayofWeek = datetime.datetime.today().weekday()
    service_ids = []
    #service_ids = ["Daily"]
    #service_id_rules = {"Weekday": [1,1,1,1,1,0,0], "Weekend": [0,0,0,0,0,1,1], "FriSat": [0,0,0,0,1,1,0], "WkExFri": [1,1,1,1,0,0,0], # Rules regarding which days specific service IDs correspond to
    #                    "WkExMon":[0,1,1,1,1,0,0], "ExSat":[1,1,1,1,1,0,1], "ExSun": [1,1,1,1,1,1,0], "ExTue": [1,0,1,1,1,1,1],
    #                    "ExWed":[1,1,0,1,1,1,1], "Monday":[1,0,0,0,0,0,0], "Tuesday":[0,1,0,0,0,0,0], "Wednesday":[0,0,1,0,0,0,0],
    #                    "Thursday":[0,0,0,1,0,0,0], "Friday":[0,0,0,0,1,0,0],"Saturday":[0,0,0,0,0,1,0],"Sunday":[0,0,0,0,0,0,1],
    #                    }
    #for key,value in service_id_rules.items(): # Use the correct rules for the day of the week
    #    if value[dayofWeek] == 1:
    #        service_ids.append(key)
    # New service ID Logic
    daysofweek = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
    date = datetime.datetime.today()
    dateNum = int(date.strftime("%Y%m%d")) # Create a number representing today's date

    validServiceIDs=calendar[(calendar["start_date"].astype(int) <= dateNum) & (calendar["end_date"].astype(int) >= dateNum) & (calendar[daysofweek[dayofWeek]] == 1)] # Use only Service IDs which have today in their date range and are the correct day
    print(validServiceIDs.head(20))
    service_ids = validServiceIDs["service_id"].tolist() # Get the list of service IDs which are valid

    exceptionsAdded = calendardates[(calendardates["date"].astype(int) == dateNum) & (calendardates["exception_type"].astype(int) == 1)] # Deal with exceptions in the service IDs- added service
    exceptionsRemoved = calendardates[(calendardates["date"].astype(int) == dateNum) & (calendardates["exception_type"].astype(int) == 2)] # Deal with exceptions in the service IDs- removed service
    print(exceptionsAdded.head(20))
    print(exceptionsRemoved.head(20))

    service_id_set = ( set(service_ids) - set(exceptionsRemoved["service_id"].tolist()) ) | set( exceptionsAdded["service_id"].tolist() )
    service_ids = list(service_id_set)
    print(service_ids)

    tripsRunningToday = trips[trips["service_id"].isin(service_ids)] # Filter off trips that are running today
    #print("tripsRunningToday")
    #print(tripsRunningToday.head(20))
    print(f"Found {len(tripsRunningToday)} trips running today")

    print("Creating Trips at Stop")
    #Convert the displayed stop number to the stop ID
    stopID = stops.get(StopNum, "1006-3a3acd71").get("stop_id") #default to stop E lower albert
    print(stopID)

    tripsAtStop = stopData[(stopData["stop_id"] == stopID) & (stopData["pickup_type"] == 0)] # Only include trips stopping at the desired stop, and remove terminating trips
    #print("TripsAtStop")
    #print(tripsAtStop.head(20))
    print(f"Found {len(tripsAtStop)} trips stopping at the stop")

    print("Creating Combined Trip List")
    CombinedTripList = pd.merge(tripsRunningToday, tripsAtStop, on="trip_id", how="inner") # get a table of every trip which will stop at that stop
    CombinedTripList["sched_secs"] = pd.to_timedelta(CombinedTripList["departure_time"]).dt.total_seconds().astype(int)
    #print("CombinedTripList")
    #print(CombinedTripList.head(20))
    print(f"Found {len(CombinedTripList)} trips")
    

def GetTripUpdates():
    try:
        headers = {"Ocp-Apim-Subscription-Key": API_KEY} # send a request
        response = requests.get(f"{BASE_URL}/tripupdates", headers=headers)
        if response.status_code != 200:
            print("Error fetching data:", response.text)
            return []
        data = response.json()
        return data.get("response", {}).get("entity", [])
    except:
        return []

def getVehicles():
    try:
        headers = {"Ocp-Apim-Subscription-Key": API_KEY} # send a request
        response = requests.get(f"{BASE_URL}/vehiclelocations", headers=headers)
        if response.status_code != 200:
            print("Error fetching data:", response.text)
            return []
        data = response.json()
        return data.get("response", {}).get("entity", [])
    except:
        return []

def CheckDepartures():
    global listofdfs
    global maxpg
    print("Live departures")
    tripUpdates = GetTripUpdates()
    CombinedTripList["pred_secs"] = "NT" # Default all predicted trip times to "NT"- not tracking
    CombinedTripList["occupancy"] = "NT"
    tempTripList = CombinedTripList
    for tripUpdate in tripUpdates:
        tripID = tripUpdate.get("trip_update", {}).get("trip", {}).get("trip_id", "") # Iterate through all trip updates
        # print(tripID)
        delayNum = int(tripUpdate.get("trip_update", {}).get("delay", "")) # Get the delay number
        if tripID in tempTripList["trip_id"].values and isinstance(delayNum, int): # If the trip update is for one of the trips that stop at the stop and the delay number is valid, use its delay value to create a more accurate predicted time
            #print("Matching trip Found")
            mask = CombinedTripList["trip_id"] == tripID
            tempTripList.loc[mask, "pred_secs"] = tempTripList.loc[mask, "sched_secs"].astype(int)+delayNum
            tempTripList.loc[mask, "occupancy"] = "Unknown" # Tracking but unknown until an occupancy number is found

    vehicles = getVehicles()
    for vehicle in vehicles:
        details = vehicle.get("vehicle", {})
        tripID = details.get("trip", {}).get("trip_id", "Unknown")
        schedRel = details.get("trip", {}).get("schedule_relationship", 0)
        stopSchedRel = details.get("stop_time_update", {}).get("schedule_relationship", 0)
        if schedRel == 3 or stopSchedRel == 1: # Trip is cancelled (trip level schedule relationship is 3) or stop is skipped (stop level schedule relationship is 1)
            tempTripList = tempTripList[tempTripList["trip_id"] != tripID] # Remove that trip from the circulating trip list, but don't permanently delete it in case the trip is reinstated
            continue
        if tripID in tempTripList["trip_id"].values: # Use VehicleLocations to search for whether or not occupancy data is available and apply it to the available trips
            #print("Matching trip Found")
            mask = CombinedTripList["trip_id"] == tripID
            tempTripList.loc[mask, "occupancy"] = details.get("occupancy_status", "Unknown")

    tempTripList["stop_headsign"]=tempTripList["stop_headsign"].str.title()

    tempTripList["sort_time"] = tempTripList["pred_secs"] # create a timestamp for sorting
    mask = tempTripList["pred_secs"] == "NT"
    tempTripList.loc[mask, "sort_time"] = tempTripList.loc[mask, "sched_secs"]

    
    tempTripList=tempTripList.sort_values("sort_time")
    #print(tempTripList.to_string())
    
    now = datetime.datetime.now()
    timeNow = 3600*now.hour + 60*now.minute + now.second
    tempTripList = tempTripList[(tempTripList["sort_time"]>timeNow-margin) & (tempTripList["sort_time"]<timeNow+maxtime)] # sort the temporary trip list by sort time after removing trips which have already departed
    nextArrByDest = {dest: df for dest, df in tempTripList.groupby("stop_headsign")} # group the next departures by destination

    print(f"{StopNum}: {stops.get(StopNum, '1006-3a3acd71').get('stop_name')}")
    listofdfs = []
    for dest, df in nextArrByDest.items():
        df = df.head(2).copy() # Trim to next 2 departures
        mask1 = df["pred_secs"] == "NT"
        mask2 = ~mask1
        df.loc[mask1, "eta"] = (pd.to_datetime(df.loc[mask1, "departure_time"], format="%H:%M:%S").dt.strftime("%I:%M%p").str.lower().str.lstrip("0")) # set values for the ETA. In this case NT gets replaced with scheduled time
        temp1 = df.loc[mask2, "pred_secs"] - timeNow # Pull stuff that's tracking into a separate temporary dataframe for processing
        temp1 = temp1.where(temp1>60, other="Now") # Stuff that will show a number, otherwise if the time to departure is less than a minute, set it to "now"
        mask3 = temp1 != "Now"
        temp1.loc[mask3] = (temp1.loc[mask3]/60).round().astype(int).astype(str)+" min" # Calculate the minutes to departure
        df.loc[mask2, "eta"] = temp1 # Paste the temporary dataframe back onto the original
        listofdfs.append(df)
        print(df.to_string())
    maxpg = ceil(len(listofdfs)/5)

    #print(tempTripList.to_string())

def updateScreen(pg, maxpg):
    screen.fill(DKBLUE)

    screen.blit(font1.render(f"Destination", True, WHITE), (lmargin*0.05, voffset1*rowht)) # "Destination" text
    screen.blit(font1.render(f"Next Arrivals", True, WHITE), (lmargin*1.05, voffset1*rowht))
    pygame.draw.line(screen, WHITE, (0, rowht), (screendim[0], rowht), 4) # Top Line

    showdfsnow = listofdfs[(5*(pg-1)):((5*pg))] # take pages
    z = 1
    for df in showdfsnow: 
        dest = df.at[df.index[0], "stop_headsign"]
        screen.blit(font2.render(dest, True, WHITE), (lmargin*0.05, (z+voffset2)*rowht) ) # Write the destination for each row
        for y in range(len(df)):
            rte = routes.get(df.at[df.index[y], "route_id"], None)
            pygame.draw.rect(screen, CYAN, (1.05*lmargin+y*cellwd+y*cellgap, (z+celloffset)*rowht, cellwd*0.4, rowht*(1-2*celloffset)), border_radius = int(rowht*0.1)) # Create the rectangles the routes are drawn in
            rtetxt = font2.render(rte, True, BLACK)
            screen.blit(rtetxt, (1.05*lmargin+(y+0.2)*cellwd+y*cellgap-rtetxt.get_rect()[2]/2, (z+voffset2)*rowht) ) # Route numbers. Should be centred in the route rectangles

            eta = df.at[df.index[y], "eta"]
            etatxt =font3.render(eta, True, WHITE)
            screen.blit(etatxt, (1.05*lmargin+(y+0.425)*(cellwd)+y*cellgap, (z+textoffset)*rowht)) # ETAs- use a smaller font

            occ = df.at[df.index[y], "occupancy"] # Occupancies
            if occ == "NT":
                screen.blit(font4.render("Scheduled", True, WHITE), (1.05*lmargin+(y+0.425)*cellwd+y*cellgap, (z+textoffset)*rowht + etatxt.get_rect()[3])) # Horizontally aligned with ETA numbers, but below
            elif occ in range(0,6): # check the occupancy is a valid number
                screen.blit(images[occ], (1.05*lmargin+(y+0.425)*cellwd+y*cellgap, (z+iconoffset)*rowht + etatxt.get_rect()[3]))

            if y>0: #need to show the "then" sign
                screen.blit(font4.render("then", True, WHITE), (1.05*lmargin+y*cellwd+(y-1.2)*cellgap, (z+0.4)*rowht))
            
        pygame.draw.line(screen, LTBLUE, (0, (z+1)*rowht), (screendim[0], (z+1)*rowht), 4) # Draw separating line for each destination

        z+=1
    
    pgtxt = font2.render(f"Page {pg} of {maxpg}", True, WHITE) # Write the page number
    screen.blit(pgtxt, ((screendim[0])-(pgtxt.get_rect()[2]+0.05*lmargin),(6.5+voffset2)*rowht))
    #leftcirclecentre = screendim[0]/2 - (maxpg-1)/2*circlespacing
    #for k in range(0,maxpg):
    #    if k == pg-1:
    #        pygame.draw.circle(screen, WHITE, (leftcirclecentre + k*circlespacing, 6.25*rowht), circlesize, width=0)
    #    else:
    #        pygame.draw.circle(screen, WHITE, (leftcirclecentre + k*circlespacing, 6.25*rowht), circlesize, width=int(0.2*circlesize))

        

    #print(pgtxt.get_rect())
    #pygame.display.update()

def drawServiceInfo():
    global scroll
    scroll = scroll + scrollamt*screendim[0]
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            pygame.quit()
            break
    if len(svcinfo) == 2 and svcinfo[0] in svcinfocol.keys():
        pygame.draw.rect(screen, svcinfo[0], (0, 6*rowht, screendim[0], 0.5*rowht))
        textobj = font4.render(svcinfo[1], True, svcinfocol.get(svcinfo[0], WHITE))# Display Service Info if available
    else:
        pygame.draw.rect(screen, DKBLUE, (0, 6*rowht, screendim[0], 0.5*rowht))
        textobj = font4.render(f"Stop {StopNum}: {stops.get(StopNum, '1006-3a3acd71').get('stop_name')}", True, WHITE)# Print stop name and ID if no service info            
    if scroll > textobj.get_rect()[2]:
        scroll = -screendim[0]   
    if textobj.get_rect()[2] < screendim[0]-0.1*lmargin:
        scroll = 0
    screen.blit(textobj, (max(0,(screendim[0]-textobj.get_rect()[2])/2)-scroll, (6.25)*rowht-textobj.get_rect()[3]/2) )

    pygame.draw.rect(screen, LTBLUE, (0, 6.5*rowht, lmargin, rowht)) # Clock Box
    now = datetime.datetime.now().time().strftime("%I:%M:%S%p").lstrip("0").lower()
    screen.blit(font1.render(now, True, WHITE), (lmargin*0.05, (6.5+voffset1)*rowht) ) # Clock
    pygame.display.update()

# Colour Definitions for Pygame- these are AT Theme colours
WHITE = (255, 255, 255)
CYAN = (122, 185, 203)
DKBLUE = (27, 54, 82)
LTBLUE = (50, 82, 116)
BLACK = (0,0,0)
YELLOW = (255,221,0)
PINK = (202,0,118)


LoadGTFS()
CreateTodaysTrips()
pygame.init()
pygame.font.init()
screendim = tuple(map(int, config.get("Settings", "SCREEN_SIZE", fallback="1920,1080").split(",")))

rowht = screendim[1]/7.5 # Create margins on the screen that are flexible and dependent on screen size. Rows divide screen into 9 parts
lmargin = 0.32*screendim[0] # Left margin takes up 30% of vertical space
cellwd = int(9*screendim[0]/30) # Each departure takes up 7/30 of vertical space
cellgap = int(2*screendim[0]/30)

fsize1 = int(rowht/1.3) # Define font sizes based on the dimensions of the screen
font1 = pygame.font.SysFont("Gotham Narrow Medium", fsize1)
fsize2 = int(rowht/1.5)
font2 = pygame.font.SysFont("Gotham Narrow Medium", fsize2)
fsize3 = int(rowht/1.8)
font3 = pygame.font.SysFont("Gotham Narrow Medium", fsize3)
fsize4 = int(rowht/3.1)
font4 = pygame.font.SysFont("Gotham Narrow Medium", fsize4)

voffset1 = 0.15
voffset2 = 0.18
celloffset = 0.15
textoffset = 0.05
imght = 0.25 # Occupancy label images should take up 0.3 of the row height
iconoffset = 0.05
circlespacing = int(0.5*rowht)
circlesize = int(0.175*rowht)
images = []
# Custom service information to be displayed can be added here. Colour of background followed by the message. Message automatically scrolls.
svcinfo = [PINK, "Reduced services will run over the Christmas holidays and New Year holidays. Please check before you travel and allow extra time."]
# Service info colours- background colour and corresponding text colour
svcinfocol = {PINK: WHITE, YELLOW: BLACK, DKBLUE: WHITE}
scrollamt = 0.002

for k in range(0, 6):
    tempimg = pygame.image.load(os.path.join(GTFS_FOLDER, f"occupancy\{k}.png"))
    scale = imght*rowht/tempimg.get_size()[1]
    targimght = imght*rowht
    targimgwd = int(scale*tempimg.get_size()[0]) # Create a target width
    resized = pygame.transform.smoothscale(tempimg, (targimgwd, targimght))
    images.append(resized)

screfreshinterval = 0.04
pageinterval = 15
updateinterval = 30
maxpg = 1


screen=pygame.display.set_mode(screendim)
c=0
pg = 1
scroll = 0
starttime = datetime.datetime.now()
lastDepCheck = starttime-datetime.timedelta(seconds=30.1)
lastPageChange = starttime-datetime.timedelta(seconds=30.1)
lastScreenUpdate = starttime-datetime.timedelta(seconds=30.1)
lastServiceInfo = starttime-datetime.timedelta(seconds=30.1)
while True:
    timenow = datetime.datetime.now()
    if (timenow-lastDepCheck).total_seconds() >= updateinterval:
        lastDepCheck=timenow
        threading.Thread(target=CheckDepartures).start() 
        #print("checkdepartures")
    if (timenow-lastPageChange).total_seconds() >= pageinterval:
        lastPageChange=timenow
        pg += 1
        if pg > maxpg:
            pg = 1
        #print("nextpage")
    if (timenow-lastServiceInfo).total_seconds() >= screfreshinterval:
        lastServiceInfo=timenow
         # Draw the service info, only allow the service information to be updated afterwards
        if c%int(1/screfreshinterval) == 0:
            updateScreen(pg, maxpg)
        drawServiceInfo()
        c+=1
        #print("infoupdate")
    #print("newloop")
    sleep(0.001)
