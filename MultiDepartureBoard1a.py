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
RTStops = {4200: "Northbound Stop B", 4222: "Southbound Stop A"} # Stops where the rapid service goes- stop number references the description
LocalStops = {4223: "D", 4225: "C", 4220: "E"} # Stops where local buses go- stop number referencing the stop letter

#RTStops = {9001: "Platform 1", 9002: "Platform 2", 9003: "Platform 3", 9004: "Platform 4"}
#LocalStops = {1002: "A", 1003: "B", 1004: "C", 1005: "D", 1006: "E"}

# HEADING CONFIGURATION
StationName = "Welcome to Constellation Bus Station" #"Welcome to Te Komititanga"
RTName = "Busway Services" #"Trains from Waitemata Stn" 
LocalName = "Local Buses" #"Buses from Lower Albert St"

margin = 30 # How old can trips be before they are discarded- this is a default

GTFS_FOLDER = os.getcwd()
CONFIG_FILE = os.path.join(GTFS_FOLDER, "config.ini")

config = configparser.ConfigParser()
config.read(CONFIG_FILE)

API_KEY = config.get("Settings", "API_KEY", fallback=None)
BASE_URL = "https://api.at.govt.nz/realtime/legacy/"
StopNum = config.get("Settings", "STOP_NUMBER", fallback="7036")
margin = int(config.get("Settings", "MARGIN", fallback=30))

routes = {}
stops = {}
stopData = pd.DataFrame()
trips = pd.DataFrame()
calendar = pd.DataFrame()
calendardates = pd.DataFrame()

todaysTrips = {}
processedLocalInfo = {}
RTPages = []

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
    global CombinedLocalTripList
    global CombinedRTTripList
    global RTStopIDs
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
    #stopID = stops.get(StopNum, "1006-3a3acd71").get("stop_id") #default to stop E lower albert
    #print(stopID)
    LocalStopIDs = {stops.get(str(key)).get("stop_id"):value for key, value in LocalStops.items()} # Convert to Stop IDs for local stops
    RTStopIDs = {stops.get(str(key)).get("stop_id"):value for key, value in RTStops.items()}
    print("Finding Stop IDs")
    print(LocalStopIDs)
    print(RTStopIDs)
    print(list(LocalStopIDs.keys()))
    print(list(LocalStopIDs.keys()))

    LocalTripsAtStop = stopData.loc[(stopData["stop_id"].isin(list(LocalStopIDs.keys() ))) & (stopData["pickup_type"] == 0)] # Use only trips which stop local stops and are picking up passengers so terminating services aren't included
    LocalTripsAtStop.loc[:, "StopLetter"] = LocalTripsAtStop["stop_id"].astype(str).map(LocalStopIDs)
    #print("TripsAtStop")
    print(LocalTripsAtStop.head(20))
    print(f"Found {len(LocalTripsAtStop)} trips stopping at local stops")

    RTTripsAtStop = stopData.loc[(stopData["stop_id"].isin(list(RTStopIDs.keys()))) & (stopData["pickup_type"] == 0)] # Use only trips which stop RT stops and are picking up passengers so terminating services aren't included
    RTTripsAtStop.loc[:, "StopLetter"] = RTTripsAtStop["stop_id"].astype(str).map(RTStopIDs)
    #print("TripsAtStop")
    print(RTTripsAtStop.head(20))
    print(f"Found {len(RTTripsAtStop)} trips stopping at RT stops")    

    print("Creating Combined Trip Lists")
    CombinedLocalTripList = pd.merge(tripsRunningToday, LocalTripsAtStop, on="trip_id", how="inner") # get a table of every trip which will stop at that stop
    CombinedLocalTripList["sched_secs"] = pd.to_timedelta(CombinedLocalTripList["departure_time"]).dt.total_seconds().astype(int)
    #print("CombinedTripList")
    print(CombinedLocalTripList.head(20))
    print(f"Found {len(CombinedLocalTripList)} Local trips")

    CombinedRTTripList = pd.merge(tripsRunningToday, RTTripsAtStop, on="trip_id", how="inner") # get a table of every trip which will stop at that stop
    CombinedRTTripList["sched_secs"] = pd.to_timedelta(CombinedRTTripList["departure_time"]).dt.total_seconds().astype(int)
    #print("CombinedTripList")
    print(CombinedRTTripList.head(20))
    print(f"Found {len(CombinedRTTripList)} RT trips")


    

def GetTripUpdates():
    try:
        headers = {"Ocp-Apim-Subscription-Key": API_KEY} # send a request
        response = requests.get(f"{BASE_URL}/tripupdates", headers=headers, verify=False)
        if response.status_code != 200:
            print("Error fetching trip updates:", response.text)
            return []
        data = response.json()
        return data.get("response", {}).get("entity", [])
    except Exception as e:
        print("Could not fetch trip updates due to "+ str(e))
        return []

def getVehicles():
    try:
        headers = {"Ocp-Apim-Subscription-Key": API_KEY} # send a request
        response = requests.get(f"{BASE_URL}/vehiclelocations", headers=headers, verify=False)
        if response.status_code != 200:
            print("Error fetching vehicles:", response.text)
            return []
        data = response.json()
        return data.get("response", {}).get("entity", [])
    except:
        print("Could not fetch vehicles")
        return []

def CheckDepartures():
    global processedLocalInfo
    global RTPages
    global maxpg
    print("Live departures")
    tripUpdates = GetTripUpdates()
    #print(tripUpdates)

    # Local Trips
    CombinedLocalTripList["pred_secs"] = "NT" # Default all predicted trip times to "NT"- not tracking
    CombinedLocalTripList["occupancy"] = "NT"

    CombinedRTTripList["pred_secs"] = "NT" # Default all predicted trip times to "NT"- not tracking
    CombinedRTTripList["occupancy"] = "NT"

    tempLocalTripList = CombinedLocalTripList
    tempRTTripList = CombinedRTTripList
    for tripUpdate in tripUpdates:
        tripID = tripUpdate.get("trip_update", {}).get("trip", {}).get("trip_id", "") # Iterate through all trip updates
        #print(tripID)
        delayNum = int(tripUpdate.get("trip_update", {}).get("delay", "")) # Get the delay number
        if tripID in tempLocalTripList["trip_id"].values and isinstance(delayNum, int): # If the trip update is for one of the trips that stop at the stop and the delay number is valid, use its delay value to create a more accurate predicted time
            #print("Matching trip Found")
            mask = CombinedLocalTripList["trip_id"] == tripID
            tempLocalTripList.loc[mask, "pred_secs"] = tempLocalTripList.loc[mask, "sched_secs"].astype(int)+delayNum
            tempLocalTripList.loc[mask, "occupancy"] = "Unknown" # Tracking but unknown until an occupancy number is found
        if tripID in tempRTTripList["trip_id"].values and isinstance(delayNum, int): # If the trip update is for one of the trips that stop at the stop and the delay number is valid, use its delay value to create a more accurate predicted time
            #print("Matching trip Found")
            mask = CombinedRTTripList["trip_id"] == tripID
            tempRTTripList.loc[mask, "pred_secs"] = tempRTTripList.loc[mask, "sched_secs"].astype(int)+delayNum
            tempRTTripList.loc[mask, "occupancy"] = "Unknown" # Tracking but unknown until an occupancy number is found

    vehicles = getVehicles()
    for vehicle in vehicles:
        details = vehicle.get("vehicle", {})
        tripID = details.get("trip", {}).get("trip_id", "Unknown")
        schedRel = details.get("trip", {}).get("schedule_relationship", 0)
        stopSchedRel = details.get("stop_time_update", {}).get("schedule_relationship", 0)
        if schedRel == 3 or stopSchedRel == 1: # Trip is cancelled (trip level schedule relationship is 3) or stop is skipped (stop level schedule relationship is 1)
            tempLocalTripList = tempLocalTripList[tempLocalTripList["trip_id"] != tripID] # Remove that trip from the circulating trip list, but don't permanently delete it in case the trip is reinstated
            continue

        if tripID in tempLocalTripList["trip_id"].values: # Use VehicleLocations to search for whether or not occupancy data is available and apply it to the available trips
            #print("Matching trip Found")
            mask = CombinedLocalTripList["trip_id"] == tripID
            tempLocalTripList.loc[mask, "occupancy"] = details.get("occupancy_status", "Unknown")
        if tripID in tempRTTripList["trip_id"].values: # Use VehicleLocations to search for whether or not occupancy data is available and apply it to the available trips
                    #print("Matching trip Found")
                    mask = CombinedRTTripList["trip_id"] == tripID
                    tempRTTripList.loc[mask, "occupancy"] = details.get("occupancy_status", "Unknown")

    tempLocalTripList["stop_headsign"]=tempLocalTripList["stop_headsign"].str.title() # Correct Capitalisation
    tempRTTripList["stop_headsign"]=tempRTTripList["stop_headsign"].str.title()

    tempLocalTripList["sort_time"] = tempLocalTripList["pred_secs"] # create a timestamp for sorting
    tempRTTripList["sort_time"] = tempRTTripList["pred_secs"]

    mask = tempLocalTripList["pred_secs"] == "NT" # For non tracking trips, set the sort time to the scheduled time
    tempLocalTripList.loc[mask, "sort_time"] = tempLocalTripList.loc[mask, "sched_secs"]
    mask = tempRTTripList["pred_secs"] == "NT"
    tempRTTripList.loc[mask, "sort_time"] = tempRTTripList.loc[mask, "sched_secs"]

    tempLocalTripList=tempLocalTripList.sort_values("sort_time")
    tempRTTripList=tempRTTripList.sort_values("sort_time")

    
    now = datetime.datetime.now()
    timeNow = 3600*now.hour + 60*now.minute + now.second
    tempLocalTripList = tempLocalTripList[tempLocalTripList["sort_time"]>timeNow-margin] # sort the temporary trip list by sort time after removing trips which have already departed
    tempRTTripList = tempRTTripList[tempRTTripList["sort_time"]>timeNow-margin]

    nextLocalArrByRouteDest = {dest: df for dest, df in tempLocalTripList.groupby(["route_id", "stop_headsign"])} # group the next departures by destination and route number
    #nextLocalArrByRouteDest = sorted(nextLocalArrByRouteDest.items())

    print("RT Stops")
    nextRTArrByStop = {stop: df for stop,df in tempRTTripList.groupby("stop_id")} # Break it up into smaller dictionaries for each RT stop
    RTPages = []
    rowsused = 0
    CurrentPage = []
    for stop, info in nextRTArrByStop.items(): # Process information for each stop
        print(RTStopIDs.get(stop))
        perStop = []
        for dest, df in info.groupby("stop_headsign"): # For each stop, group by destination and sort each one
            df = df.head(2).copy() # Trim to next 2 departures
            mask1 = df["pred_secs"] == "NT"
            mask2 = ~mask1
            df.loc[mask1, "eta"] = df.loc[mask1, "departure_time"].str.slice(0,5) # set values for the ETA. In this case NT gets replaced with scheduled time
            temp1 = df.loc[mask2, "pred_secs"] - timeNow # Pull stuff that's tracking into a separate temporary dataframe for processing
            temp1 = temp1.where(temp1>60, other="Now") # Stuff that will show a number, otherwise if the time to departure is less than a minute, set it to "now"
            mask3 = temp1 != "Now"
            temp1.loc[mask3] = (temp1.loc[mask3].astype(float)/60).round().astype(int).astype(str)+"min" # Calculate the minutes to departure
            df.loc[mask2, "eta"] = temp1 # Paste the temporary dataframe back onto the original
            perStop.append(df) # Each destination gets its own dataframe
            print(df.to_string())
        if (rowsused + len(perStop) + 1) <= 10: # If the destinations associated with a stop fit on the page, then add it to that page
            CurrentPage.append((RTStopIDs.get(stop), perStop))   
            rowsused = rowsused + len(perStop) + 1
        else: # It won't fit, so add the current page to the list of pages and add it to a new page
            RTPages.append(CurrentPage)
            CurrentPage = [perStop]
            rowsused = len(perStop) + 1
    if CurrentPage is not None:
        RTPages.append(CurrentPage)    
        


    

    #print(f"{StopNum}: {stops.get(StopNum, '1006-3a3acd71').get('stop_name')}")

    print("Local Stops")
    processedLocalInfo = {} # Prepare LOCAL destinations as a dictionary of dataframes
    for routedest, df in nextLocalArrByRouteDest.items():
        df = df.head(2).copy() # Trim to next 2 departures
        mask1 = df["pred_secs"] == "NT"
        mask2 = ~mask1
        df.loc[mask1, "eta"] = df.loc[mask1, "departure_time"].str.slice(0,5) # set values for the ETA. In this case NT gets replaced with scheduled time
        temp1 = df.loc[mask2, "pred_secs"] - timeNow # Pull stuff that's tracking into a separate temporary dataframe for processing
        temp1 = temp1.where(temp1>60, other="Now") # Stuff that will show a number, otherwise if the time to departure is less than a minute, set it to "now"
        mask3 = temp1 != "Now"
        temp1.loc[mask3] = (temp1.loc[mask3].astype(float)/60).round().astype(int).astype(str)+"min" # Calculate the minutes to departure
        df.loc[mask2, "eta"] = temp1 # Paste the temporary dataframe back onto the original
        processedLocalInfo[routedest] = df
        print(df.to_string())
    maxpg = ceil(len(processedLocalInfo)/10)

    #print(tempTripList.to_string())

def updateScreen(pg, maxpg, rtpage):
    global processedLocalInfo
    screen.fill(DKBLUE)

    
    pygame.draw.line(screen, WHITE, (0, rowht), (screendim[0], rowht), 4) # Top Line
    
    screen.blit(font1.render(LocalName, True, WHITE), (RTwidth+localmargin*0.05, voffset1*rowht)) # Local Header text
    showdfsnow = list(processedLocalInfo.items())[(10*(pg-1)):((10*pg))] # take pages
    z = 1
    for key, df in showdfsnow: 
        dest = key[1]
        rte = routes.get(key[0])
        pygame.draw.rect(screen, CYAN, (RTwidth+0.03*localmargin, (z+celloffset)*rowht, localmargin*0.25, rowht*(1-2*celloffset)), border_radius = int(rowht*0.1)) # Create the rectangles the routes are drawn in
        rtetxt = font2.render(rte, True, BLACK)
        screen.blit(rtetxt, (RTwidth+0.155*localmargin-rtetxt.get_rect()[2]/2, (z+voffset2)*rowht) ) # Route numbers. Should be centred in the route rectangles
        screen.blit(font2.render(dest, True, WHITE), (RTwidth+localmargin*0.3, (z+voffset2)*rowht) ) # Write the destination for each row

        for y in range(len(df)):
            eta = df.at[df.index[y], "eta"]
            etatxt =font3.render(eta, True, WHITE)
            screen.blit(etatxt, (RTwidth+1.05*localmargin+(y+0.4)*localcellwd, (z+celloffset)*rowht)) # ETAs- use a smaller font

            occ = df.at[df.index[y], "occupancy"] # Occupancies
            if occ == "NT":
                screen.blit(font4.render("Scheduled", True, WHITE), (RTwidth+1.05*localmargin+(y+0.4)*localcellwd, (z)*rowht + etatxt.get_rect()[3])) # Horizontally aligned with ETA numbers, but below
            elif occ in range(0,6): # check the occupancy is a valid number
                screen.blit(images[occ], (RTwidth+1.05*localmargin+(y+0.4)*localcellwd, (z+iconoffset)*rowht + etatxt.get_rect()[3]))
            if y == 0:
                stopletter = df.at[df.index[y], "StopLetter"]
                screen.blit(font3.render(stopletter, True, WHITE), (RTwidth+1.05*localmargin+(y+0.05)*localcellwd, (z+celloffset)*rowht))
                screen.blit(font4.render("Stop", True, WHITE), (RTwidth+1.05*localmargin+(y+0.05)*localcellwd, (z)*rowht + etatxt.get_rect()[3]))
            if y >= 1:
                screen.blit(font4.render("then", True, WHITE), (RTwidth+1.05*localmargin+(y+0.1)*localcellwd, (z+0.3)*rowht))
            
        pygame.draw.line(screen, LTBLUE, (RTwidth, (z+1)*rowht), (screendim[0], (z+1)*rowht), 4) # Draw separating line for each destination

        z+=1
    
    pgtxt = font2.render(f"Page {pg} of {maxpg}", True, WHITE) # Write the page number
    screen.blit(pgtxt, (RTwidth+(localwidth/2)-(pgtxt.get_rect()[2]/2),(11+voffset2)*rowht))

    screen.blit(font1.render(RTName, True, WHITE), (lmargin*0.05, voffset1*rowht)) # Rapid Transit Header text
    if len(RTPages) > 0:
        rowindex = 1
        thisPage = RTPages[rtpage] # Stops to show on this page
        for stopName, stopdfs in thisPage:
            pygame.draw.rect(screen, LTBLUE, (0, rowindex*rowht, RTwidth, rowht) ) # Draw the stop name
            screen.blit(font2.render(stopName, True, WHITE), (0.03*lmargin, (rowindex + voffset2)*rowht))
            pygame.draw.line(screen, WHITE, (0, rowindex*rowht), (RTwidth, rowindex*rowht), 4)
            rowindex += 1
            for df in stopdfs:
                dest = df.at[df.index[0], "stop_headsign"]
                screen.blit(font2.render(dest, True, WHITE), (lmargin*0.03, (rowindex+voffset2)*rowht) ) # Write the destination for each row

                for x in range(len(df)):
                    rte = routes.get(df.at[df.index[x], "route_id"], None)
                    pygame.draw.rect(screen, CYAN, (1.05*lmargin+x*cellwd, (rowindex+celloffset)*rowht, cellwd*0.4, rowht*(1-2*celloffset)), border_radius = int(rowht*0.1)) # Create the rectangles the routes are drawn in
                    rtetxt = font2.render(rte, True, BLACK)
                    screen.blit(rtetxt, (1.05*lmargin+(x+0.2)*cellwd-rtetxt.get_rect()[2]/2, (rowindex+voffset2)*rowht) ) # Route numbers. Should be centred in the route rectangles
                    
                    eta = df.at[df.index[x], "eta"]
                    etatxt =font3.render(eta, True, WHITE)
                    screen.blit(etatxt, (1.05*lmargin+(x+0.425)*cellwd, (rowindex+celloffset)*rowht)) # ETAs- use a smaller font
                    
                    occ = df.at[df.index[x], "occupancy"] # Occupancies
                    if occ == "NT":
                        screen.blit(font4.render("Scheduled", True, WHITE), (1.05*lmargin+(x+0.425)*cellwd, rowindex*rowht + etatxt.get_rect()[3])) # Horizontally aligned with ETA numbers, but below
                    elif occ in range(0,6): # check the occupancy is a valid number
                        screen.blit(images[occ], (1.05*lmargin+(x+0.425)*cellwd, (rowindex+iconoffset)*rowht + etatxt.get_rect()[3]))
                pygame.draw.line(screen, LTBLUE, (0, (rowindex+1)*rowht), (RTwidth, (rowindex+1)*rowht), 4) # Draw separating line for each destination
                rowindex += 1
    RTpgtxt = font2.render(f"Page {rtpage + 1} of {len(RTPages)}", True, WHITE) # Write the page number
    screen.blit(RTpgtxt, ((RTwidth/2)-(RTpgtxt.get_rect()[2]/2),(11+voffset2)*rowht))

    pygame.draw.line(screen, WHITE, (RTwidth, rowht), (RTwidth, 12*rowht), 4) # Dividing Line is printed Last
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
        pygame.draw.rect(screen, svcinfo[0], (clockmargin, 12*rowht, screendim[0]-clockmargin, rowht))
        textobj = font2.render(svcinfo[1], True, svcinfocol.get(svcinfo[0], WHITE))# Display Service Info if available
    else:
        pygame.draw.rect(screen, DKBLUE, (clockmargin, 12*rowht, screendim[0]-clockmargin, rowht))
        textobj = font2.render(StationName, True, WHITE)# Print stop name and ID if no service info            
    if scroll > textobj.get_rect()[2]:
        scroll = clockmargin-screendim[0]   
    if textobj.get_rect()[2] < screendim[0]-clockmargin:
        scroll = 0
    screen.blit(textobj, (clockmargin*1.05-scroll, (12+voffset2)*rowht) ) 

    pygame.draw.rect(screen, LTBLUE, (0, 12*rowht, clockmargin, rowht)) # Clock Box
    now = datetime.datetime.now().time().strftime("%H:%M:%S")
    screen.blit(font1.render(now, True, WHITE), (clockmargin*0.05, (12+voffset1)*rowht) ) # Clock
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

RTwidth = screendim[0]*0.5
localwidth = screendim[0]*0.5

rowht = screendim[1]/13 # Create margins on the screen that are flexible and dependent on screen size. Rows divide screen into 9 parts
lmargin = 0.33*RTwidth # Left margin takes up 30% of vertical space
cellwd = int(0.33*RTwidth) # Each departure takes up 7/30 of vertical space

localmargin = 0.47*localwidth
localcellwd = 0.25*localwidth

clockmargin = 0.25*screendim[0]

fsize1 = int(rowht/1.2) # Define font sizes based on the dimensions of the screen- Heading Font
font1 = pygame.font.SysFont("Gotham Narrow Medium", fsize1)
fsize2 = int(rowht/1.5) # Route and Destination Font
font2 = pygame.font.SysFont("Gotham Narrow Medium", fsize2)
fsize3 = int(rowht/1.6) #ETA font
font3 = pygame.font.SysFont("Gotham Narrow Medium", fsize3)
fsize4 = int(rowht/2.8) # Status Font
font4 = pygame.font.SysFont("Gotham Narrow Medium", fsize4)

voffset1 = 0.15
voffset2 = 0.18
celloffset = 0.1
imght = 0.25 # Occupancy label images should take up 0.3 of the row height
iconoffset = 0.025
images = []
# Custom service information to be displayed can be added here. Colour of background followed by the message. Message automatically scrolls.
svcinfo = [] #[YELLOW, "Please use buses with more space- there might be an empty bus right behind. Move to the back of the bus to make room for more passengers."]
# Service info colours- background colour and corresponding text colour
svcinfocol = {PINK: WHITE, YELLOW: BLACK, DKBLUE: WHITE}
scrollamt = 0.005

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
rtpage = 0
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
        rtpage += 1
        if rtpage >= len(RTPages):
            rtpage = 0
        #print("nextpage")
    if (timenow-lastServiceInfo).total_seconds() >= screfreshinterval:
        lastServiceInfo=timenow
         # Draw the service info, only allow the service information to be updated afterwards
        if c%int(1/screfreshinterval) == 0:
            updateScreen(pg, maxpg, rtpage)
        drawServiceInfo()
        c+=1
        #print("infoupdate")
    #print("newloop")
    sleep(0.001)
