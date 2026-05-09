import discord
from discord.ext import commands, tasks
import requests
import datetime
import pytz
from zoneinfo import ZoneInfo
import os
from webserver import keep_alive

# Define constants
bot_token = os.environ.get('bot_token')
api_key = os.environ.get('api_key')
CHANNEL_ID = 1249840156605677628  # Replace with your target channel ID

# Define all intents
intents = discord.Intents().all()

# Initialize bot with intents
bot = commands.Bot(command_prefix='/', intents=intents)

# Set Israel Timezone
israel_tz = pytz.timezone('Asia/Jerusalem')
# Set the exact time to send the message (06:00 AM Israel time)
# zoneinfo must be used here — pytz zones attached to datetime.time use LMT offsets,
# causing discord.py to compute the wrong fire time.
send_time = datetime.time(hour=6, minute=0, tzinfo=ZoneInfo('Asia/Jerusalem'))

# Event listener for bot's on_ready event
@bot.event
async def on_ready():
    await bot.tree.sync()  # Required to sync hybrid/slash commands with Discord
    print(f'{bot.user.name} has connected to Discord!')
    
    # Start tasks only if they aren't already running (prevents reconnect crashes)
    if not daily_shorts.is_running():
        daily_shorts.start()
    if not status_updater.is_running():
        status_updater.start()

# Command to display the weather video manually
@bot.hybrid_command(name="shorts", description="Manually get the shorts forecast for tomorrow")
async def shorts(ctx: commands.Context):
    await ctx.defer()  # Acknowledge the command so it doesn't timeout while fetching the API

    # Fetch weather data for the next day
    weather_data = get_weather(next_day=True)

    # Check if weather_data contains 'forecast'
    if 'forecast' not in weather_data:
        await ctx.send("Error: Unable to fetch weather data.")
        return

    # Determine the average temperature for the afternoon the next day
    average_temp, forecast_date = get_afternoon_average_temp(weather_data, next_day=True)
    
    if average_temp is None:
        await ctx.send("Error: Could not calculate average temperature.")
        return
        
    video_path = get_video_path(average_temp)

    # Combine text and video into a single message for a clean hybrid command response
    formatted_date = datetime.datetime.strptime(forecast_date, "%Y-%m-%d").strftime("%d/%m/%Y")
    message_text = f"**{formatted_date}**\nAverage temperature: {average_temp:.2f}°C"
    
    await ctx.send(content=message_text, file=discord.File(video_path))


# Function to fetch weather data from WeatherAPI
def get_weather(next_day=False):
    # Coordinates for the location
    latitude = 32.15
    longitude = 34.83
    url = f'http://api.weatherapi.com/v1/forecast.json?key={api_key}&q={latitude},{longitude}&days=2'
    response = requests.get(url)
    data = response.json()

    # Print the JSON response for debugging
    # print(data) # Uncomment to see the raw JSON in your logs

    return data

# Function to get average temperature for the afternoon (12 PM to 6 PM Israel time, 9 AM to 3 PM UTC)
def get_afternoon_average_temp(weather_data, next_day=False):
    # Determine the correct forecast day
    forecast_day = 1 if next_day else 0

    # Define the hours for the afternoon in UTC
    afternoon_hours_utc = ['09:00', '10:00', '11:00', '12:00', '13:00', '14:00', '15:00']

    # Collect temperatures for the specified hours
    temperatures = []
    for hour in weather_data['forecast']['forecastday'][forecast_day]['hour']:
        hour_time = hour['time'].split(' ')[1]
        if hour_time in afternoon_hours_utc:
            temperatures.append(hour['temp_c'])

    # Calculate the average temperature
    if temperatures:
        average_temp = sum(temperatures) / len(temperatures)
        return average_temp, weather_data['forecast']['forecastday'][forecast_day]['date']
    return None, None

# Function to get video path based on temperature
def get_video_path(temperature):
    print(f"Calculated average temperature: {temperature}°C")  # Debugging statement
    if temperature >= 30:
        print("Selected video: very_hot.mp4")  # Debugging statement
        return "very_hot.mp4"  # Local path to the "very hot" video
    elif temperature >= 24:
        print("Selected video: hot.mp4")  # Debugging statement
        return "hot.mp4"  # Local path to the "hot" video
    elif temperature < 15:
        print("Selected video: very_cold.mp4")  # Debugging statement
        return "very_cold.mp4"  # Local path to the "very cold" video
    else:
        print("Selected video: cold.mp4")  # Debugging statement
        return "cold.mp4"  # Local path to the "cold" video


# Background Task 1: Update the bot's status with a countdown every minute
@tasks.loop(minutes=1)
async def status_updater():
    now = datetime.datetime.now(israel_tz)
    target_time = now.replace(hour=6, minute=0, second=0, microsecond=0)
    
    # If it's already past 6:00 AM today, target 6:00 AM tomorrow
    if now >= target_time:
        target_time += datetime.timedelta(days=1)
        
    time_left = target_time - now
    
    # Calculate hours and minutes remaining
    hours, remainder = divmod(int(time_left.total_seconds()), 3600)
    minutes, _ = divmod(remainder, 60)
    
    status_message = f"Next update in {hours}h {minutes}m"
    
    # Change the bot's status
    await bot.change_presence(activity=discord.Activity(type=discord.ActivityType.watching, name=status_message))


# Background Task 2: Send the video exactly at 6:00 AM Israel time
@tasks.loop(time=send_time)
async def daily_shorts():
    channel = bot.get_channel(CHANNEL_ID)
    if channel:
        # Fetch weather data for today
        weather_data = get_weather()

        # Check if weather_data contains 'forecast'
        if 'forecast' not in weather_data:
            await channel.send("Error: Unable to fetch weather data.")
            return

        # Determine the average temperature for the afternoon
        average_temp, forecast_date = get_afternoon_average_temp(weather_data)
        
        if average_temp is None:
            print("Error: Could not calculate daily average temperature.")
            return
            
        video_path = get_video_path(average_temp)

        formatted_date = datetime.datetime.strptime(forecast_date, "%Y-%m-%d").strftime("%d/%m/%Y")
        if not os.path.exists(video_path):
            await channel.send(f"**{formatted_date}**\nAverage temperature: {average_temp:.2f}°C\n(Video file `{video_path}` is missing from the server.)")
            return
        await channel.send(content=f"**{formatted_date}**\nAverage temperature: {average_temp:.2f}°C", file=discord.File(video_path))


# Keep the bot alive with a webserver
keep_alive()

# Run the bot
bot.run(bot_token)