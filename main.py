"""
Twitter/X API MCP Server - Free Tier Only

This MCP server provides tools for interacting with the X (Twitter) API v2,
limited to endpoints available in the FREE tier.

Rate Limits (Free Tier):
- Most endpoints: 1 request / 15 mins per user/app
- POST /2/tweets: 17 requests / 24 hours
- DELETE /2/tweets/:id: 17 requests / 24 hours
- GET /2/users/me: 25 requests / 24 hours
- GET /2/users/by/username/:username: 3 requests / 15 mins

NOT available in Free tier:
- Direct Messages
- Trends by WOEID (GET /2/trends/by/woeid/:id)
- User Search (GET /2/users/search)
- Full Archive Search
- Filtered Stream
"""

from fastmcp import FastMCP
import tweepy
from dotenv import load_dotenv
import os
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional, List, Dict, Any

# Load environment variables (kept for flexibility)
load_dotenv()

# Initialize MCP server
mcp = FastMCP("X API MCP Server (Free Tier)")

# Load credentials from environment variables
API_KEY = os.getenv("API_KEY")
API_SECRET = os.getenv("API_SECRET")
ACCESS_TOKEN = os.getenv("ACCESS_TOKEN")
ACCESS_TOKEN_SECRET = os.getenv("ACCESS_TOKEN_SECRET")
BEARER_TOKEN = os.getenv("BEARER_TOKEN")


def get_twitter_client():
    """Initialize Twitter API v2 client with OAuth 1.0a User Context"""
    return tweepy.Client(
        consumer_key=API_KEY,
        consumer_secret=API_SECRET,
        access_token=ACCESS_TOKEN,
        access_token_secret=ACCESS_TOKEN_SECRET
    )


def get_twitter_api_v1():
    """Initialize Twitter API v1.1 for media upload"""
    auth = tweepy.OAuth1UserHandler(
        API_KEY,
        API_SECRET,
        ACCESS_TOKEN,
        ACCESS_TOKEN_SECRET
    )
    return tweepy.API(auth)


def handle_tweepy_error(e: tweepy.TweepyException) -> Dict[str, Any]:
    """Helper to format Tweepy errors with detailed info including rate limits"""
    error_info = {"success": False, "error": str(e)}
    
    if hasattr(e, 'response') and e.response is not None:
        try:
            error_info["status_code"] = e.response.status_code
            
            if e.response.text:
                error_info["details"] = e.response.json()
            
            # Rate Limit Headers
            headers = e.response.headers
            if 'x-rate-limit-remaining' in headers:
                error_info["rate_limit_remaining"] = headers['x-rate-limit-remaining']
            if 'x-rate-limit-reset' in headers:
                import datetime
                reset_ts = int(headers['x-rate-limit-reset'])
                reset_time = datetime.datetime.fromtimestamp(reset_ts).strftime('%Y-%m-%d %H:%M:%S')
                error_info["rate_limit_reset"] = reset_time
                
        except Exception:
            error_info["raw_response"] = e.response.text
            
    return error_info


def success_response(data: Any) -> Dict[str, Any]:
    """Helper to format success responses"""
    if hasattr(data, 'data'):
        return {"success": True, "data": data.data}
    return {"success": True, "data": data}


def get_xquik_config() -> Optional[Dict[str, str]]:
    """Load optional Xquik-compatible read backend configuration"""
    api_key = os.getenv("XQUIK_API_KEY") or os.getenv("HERMES_TWEET_API_KEY")
    if not api_key:
        return None
    return {
        "api_key": api_key,
        "base_url": os.getenv("XQUIK_BASE_URL", "https://xquik.com").rstrip("/")
    }


def first_value(value: Any, keys: List[str]) -> str:
    """Return the first matching scalar from a nested API payload"""
    if not isinstance(value, dict):
        return ""
    for key in keys:
        candidate = value.get(key)
        if candidate not in (None, ""):
            return str(candidate)
    for child in value.values():
        nested = first_value(child, keys)
        if nested:
            return nested
    return ""


def metric_value(value: Any, keys: List[str]) -> int:
    """Return an integer metric from flexible X-compatible payload shapes"""
    raw = first_value(value, keys)
    if not raw:
        return 0
    try:
        return int(raw.replace(",", ""))
    except ValueError:
        return 0


def tweet_list(value: Any) -> List[Any]:
    """Extract a tweet list from common X-compatible response wrappers"""
    if isinstance(value, list):
        return value
    if not isinstance(value, dict):
        return []
    for key in ("data", "tweets", "results", "items"):
        candidate = value.get(key)
        if isinstance(candidate, list):
            return candidate
        nested = tweet_list(candidate)
        if nested:
            return nested
    return []


def normalize_tweet(tweet: Any) -> Dict[str, Any]:
    """Normalize Xquik-compatible tweets into this server's response shape"""
    return {
        "id": first_value(tweet, ["tweet_id", "tweetId", "id", "id_str", "rest_id"]),
        "text": first_value(tweet, ["text", "full_text", "fullText", "content"]),
        "created_at": first_value(tweet, ["created_at", "createdAt", "creation_date", "creationDate", "date"]),
        "author_id": first_value(tweet, ["author_id", "authorId", "user_id", "userId"]),
        "author_username": first_value(tweet, ["author_username", "authorUsername", "username", "handle", "screen_name"]),
        "public_metrics": {
            "like_count": metric_value(tweet, ["like_count", "likeCount", "favorite_count", "favoriteCount", "likes"]),
            "retweet_count": metric_value(tweet, ["retweet_count", "retweetCount", "retweets"]),
            "reply_count": metric_value(tweet, ["reply_count", "replyCount", "replies"]),
            "quote_count": metric_value(tweet, ["quote_count", "quoteCount", "quotes"]),
            "impression_count": metric_value(tweet, ["impression_count", "impressionCount", "views", "view_count", "viewCount"]),
        },
    }


def search_with_xquik(query: str, max_results: int) -> Optional[Dict[str, Any]]:
    """Search public tweets through an optional Xquik/Hermes Tweet-compatible backend"""
    config = get_xquik_config()
    if not config:
        return None

    params = urllib.parse.urlencode({"q": query, "limit": max(10, min(max_results, 100))})
    request = urllib.request.Request(
        f"{config['base_url']}/api/v1/x/tweets/search?{params}",
        headers={
            "Accept": "application/json",
            "Authorization": f"Bearer {config['api_key']}",
            "X-API-Key": config["api_key"],
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        error_text = e.read().decode("utf-8")
        return {"success": False, "error": f"Xquik search failed: {error_text}"}
    except Exception as e:
        return {"success": False, "error": f"Xquik search failed: {e}"}

    return {"success": True, "data": [normalize_tweet(tweet) for tweet in tweet_list(payload)]}


# =============================================================================
# TWEETS - Available in Free Tier
# =============================================================================

@mcp.tool()
def create_tweet(text: str, media_ids: List[str] = None, reply_to: str = None) -> Dict[str, Any]:
    """
    Post a new tweet. (Free: 17 req/24h per user, 17 req/24h per app)
    
    Args:
        text: The content of the tweet (max 280 characters)
        media_ids: Optional list of media IDs to attach (use upload_media first)
        reply_to: Optional Tweet ID to reply to
        
    Returns:
        Dictionary with created tweet data or error
    """
    client = get_twitter_client()
    try:
        response = client.create_tweet(
            text=text,
            media_ids=media_ids,
            in_reply_to_tweet_id=reply_to
        )
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def delete_tweet(tweet_id: str) -> Dict[str, Any]:
    """
    Delete a tweet by its ID. (Free: 17 req/24h per user, 17 req/24h per app)
    
    Args:
        tweet_id: The ID of the tweet to delete
        
    Returns:
        Dictionary with deletion status or error
    """
    client = get_twitter_client()
    try:
        response = client.delete_tweet(id=tweet_id)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def get_tweet(tweet_id: str) -> Dict[str, Any]:
    """
    Retrieve a specific tweet by ID. (Free: 1 req/15 min per user/app)
    
    Args:
        tweet_id: The ID of the tweet to retrieve
        
    Returns:
        Dictionary with tweet data or error
    """
    client = get_twitter_client()
    try:
        response = client.get_tweet(
            id=tweet_id,
            tweet_fields=["created_at", "public_metrics", "author_id", "lang"],
            expansions=["author_id"]
        )
        data = {
            "tweet": response.data,
            "includes": response.includes if response.includes else {}
        }
        return {"success": True, "data": str(data)}
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def get_tweets(tweet_ids: List[str]) -> Dict[str, Any]:
    """
    Retrieve multiple tweets by IDs. (Free: 1 req/15 min per user/app)
    
    Args:
        tweet_ids: List of tweet IDs to retrieve (max 100)
        
    Returns:
        Dictionary with tweets data or error
    """
    client = get_twitter_client()
    try:
        response = client.get_tweets(
            ids=tweet_ids,
            tweet_fields=["created_at", "public_metrics", "author_id"]
        )
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def get_liking_users(tweet_id: str) -> Dict[str, Any]:
    """
    Get users who liked a tweet. (Free: 1 req/15 min per user/app)
    
    Args:
        tweet_id: The ID of the tweet
        
    Returns:
        Dictionary with list of users or error
    """
    client = get_twitter_client()
    try:
        response = client.get_liking_users(id=tweet_id)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def get_quote_tweets(tweet_id: str) -> Dict[str, Any]:
    """
    Get quote tweets for a tweet. (Free: 1 req/15 min per user/app)
    
    Args:
        tweet_id: The ID of the tweet
        
    Returns:
        Dictionary with quote tweets or error
    """
    client = get_twitter_client()
    try:
        response = client.get_quote_tweets(id=tweet_id)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def get_retweeters(tweet_id: str) -> Dict[str, Any]:
    """
    Get users who retweeted a tweet. (Free: 1 req/15 min per user/app)
    
    Args:
        tweet_id: The ID of the tweet
        
    Returns:
        Dictionary with list of users or error
    """
    client = get_twitter_client()
    try:
        response = client.get_retweeters(id=tweet_id)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def search_recent_tweets(query: str, max_results: int = 10) -> Dict[str, Any]:
    """
    Search for recent tweets (last 7 days). (Free: 1 req/15 min per user/app)
    
    Args:
        query: Search query string (X API query syntax)
        max_results: Max results 10-100 (default 10)
        
    Returns:
        Dictionary with search results or error
    """
    xquik_result = search_with_xquik(query, max_results)
    if xquik_result is not None:
        return xquik_result

    client = get_twitter_client()
    try:
        response = client.search_recent_tweets(
            query=query,
            max_results=max_results,
            tweet_fields=["created_at", "public_metrics", "author_id"]
        )
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def get_recent_tweet_counts(query: str) -> Dict[str, Any]:
    """
    Get tweet counts for a search query (last 7 days). (Free: 1 req/15 min per app)
    
    Args:
        query: Search query string
        
    Returns:
        Dictionary with counts or error
    """
    client = get_twitter_client()
    try:
        response = client.get_recent_tweets_count(query=query)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def get_user_tweets(user_id: str, max_results: int = 10) -> Dict[str, Any]:
    """
    Get tweets from a user's timeline. (Free: 1 req/15 min per user/app)
    
    Args:
        user_id: The user's ID (use get_user_by_username to get ID from handle)
        max_results: Max results 5-100 (default 10)
        
    Returns:
        Dictionary with list of tweets or error
    """
    client = get_twitter_client()
    try:
        response = client.get_users_tweets(
            id=user_id,
            max_results=max_results,
            tweet_fields=["created_at", "public_metrics"]
        )
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def get_user_mentions(user_id: str, max_results: int = 10) -> Dict[str, Any]:
    """
    Get mentions for a user. (Free: 1 req/15 min per user/app)
    
    Args:
        user_id: The user's ID
        max_results: Max results 5-100 (default 10)
        
    Returns:
        Dictionary with mentions or error
    """
    client = get_twitter_client()
    try:
        response = client.get_users_mentions(id=user_id, max_results=max_results)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def get_home_timeline(max_results: int = 10) -> Dict[str, Any]:
    """
    Get the authenticated user's home timeline. (Free: 1 req/15 min per user)
    
    Args:
        max_results: Max results 1-100 (default 10)
        
    Returns:
        Dictionary with timeline tweets or error
    """
    client = get_twitter_client()
    try:
        response = client.get_home_timeline(max_results=max_results)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def get_liked_tweets(user_id: str, max_results: int = 10) -> Dict[str, Any]:
    """
    Get tweets liked by a user. (Free: 1 req/15 min per user/app)
    
    Args:
        user_id: The user's ID
        max_results: Max results 10-100 (default 10)
        
    Returns:
        Dictionary with liked tweets or error
    """
    client = get_twitter_client()
    try:
        response = client.get_liked_tweets(id=user_id, max_results=max_results)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def hide_reply(tweet_id: str, hidden: bool = True) -> Dict[str, Any]:
    """
    Hide or unhide a reply to a tweet. (Free: 1 req/15 min per user)
    
    Args:
        tweet_id: The ID of the reply tweet
        hidden: True to hide, False to unhide
        
    Returns:
        Dictionary with success status or error
    """
    client = get_twitter_client()
    try:
        response = client.hide_reply(id=tweet_id, hidden=hidden)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


# =============================================================================
# ENGAGEMENT - Available in Free Tier
# =============================================================================

@mcp.tool()
def like_tweet(tweet_id: str) -> Dict[str, Any]:
    """
    Like a tweet. (Free: 1 req/15 min per user)
    
    Args:
        tweet_id: The ID of the tweet to like
        
    Returns:
        Dictionary with success status or error
    """
    client = get_twitter_client()
    try:
        response = client.like(tweet_id=tweet_id)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def unlike_tweet(tweet_id: str) -> Dict[str, Any]:
    """
    Unlike a tweet. (Free: 1 req/15 min per user)
    
    Args:
        tweet_id: The ID of the tweet to unlike
        
    Returns:
        Dictionary with success status or error
    """
    client = get_twitter_client()
    try:
        response = client.unlike(tweet_id=tweet_id)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def retweet(tweet_id: str) -> Dict[str, Any]:
    """
    Retweet a tweet. (Free: 1 req/15 min per user)
    
    Args:
        tweet_id: The ID of the tweet to retweet
        
    Returns:
        Dictionary with success status or error
    """
    client = get_twitter_client()
    try:
        response = client.retweet(tweet_id=tweet_id)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def unretweet(tweet_id: str) -> Dict[str, Any]:
    """
    Remove a retweet. (Free: 1 req/15 min per user)
    
    Args:
        tweet_id: The ID of the tweet to unretweet
        
    Returns:
        Dictionary with success status or error
    """
    client = get_twitter_client()
    try:
        response = client.unretweet(tweet_id=tweet_id)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


# =============================================================================
# USERS - Available in Free Tier
# =============================================================================

@mcp.tool()
def get_me() -> Dict[str, Any]:
    """
    Get the authenticated user's profile. (Free: 25 req/24h per user)
    
    Returns:
        Dictionary with user profile or error
    """
    client = get_twitter_client()
    try:
        response = client.get_me(
            user_fields=["created_at", "description", "public_metrics", "verified", "location"]
        )
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def get_user_by_username(username: str) -> Dict[str, Any]:
    """
    Get user profile by username. (Free: 3 req/15 min per user/app)
    
    Args:
        username: The username (handle without @)
        
    Returns:
        Dictionary with user profile or error
    """
    client = get_twitter_client()
    try:
        response = client.get_user(
            username=username,
            user_fields=["created_at", "description", "public_metrics", "verified", "location", "url"]
        )
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def get_user_by_id(user_id: str) -> Dict[str, Any]:
    """
    Get user profile by ID. (Free: 1 req/24h per user/app)
    
    Args:
        user_id: The user's ID
        
    Returns:
        Dictionary with user profile or error
    """
    client = get_twitter_client()
    try:
        response = client.get_user(
            id=user_id,
            user_fields=["created_at", "description", "public_metrics", "verified", "location", "url"]
        )
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def get_users_by_usernames(usernames: List[str]) -> Dict[str, Any]:
    """
    Get multiple users by usernames. (Free: 1 req/24h per user/app)
    
    Args:
        usernames: List of usernames (max 100)
        
    Returns:
        Dictionary with user profiles or error
    """
    client = get_twitter_client()
    try:
        response = client.get_users(
            usernames=usernames,
            user_fields=["created_at", "description", "public_metrics", "verified"]
        )
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def get_users_by_ids(user_ids: List[str]) -> Dict[str, Any]:
    """
    Get multiple users by IDs. (Free: 1 req/24h per user/app)
    
    Args:
        user_ids: List of user IDs (max 100)
        
    Returns:
        Dictionary with user profiles or error
    """
    client = get_twitter_client()
    try:
        response = client.get_users(
            ids=user_ids,
            user_fields=["created_at", "description", "public_metrics", "verified"]
        )
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def follow_user(target_user_id: str) -> Dict[str, Any]:
    """
    Follow a user. (Free: 1 req/15 min per user)
    
    Args:
        target_user_id: The ID of the user to follow
        
    Returns:
        Dictionary with success status or error
    """
    client = get_twitter_client()
    try:
        response = client.follow_user(target_user_id=target_user_id)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def unfollow_user(target_user_id: str) -> Dict[str, Any]:
    """
    Unfollow a user. (Free: 1 req/15 min per user)
    
    Args:
        target_user_id: The ID of the user to unfollow
        
    Returns:
        Dictionary with success status or error
    """
    client = get_twitter_client()
    try:
        response = client.unfollow_user(target_user_id=target_user_id)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def mute_user(target_user_id: str) -> Dict[str, Any]:
    """
    Mute a user. (Free: 1 req/15 min per user)
    
    Args:
        target_user_id: The ID of the user to mute
        
    Returns:
        Dictionary with success status or error
    """
    client = get_twitter_client()
    try:
        response = client.mute(target_user_id=target_user_id)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def unmute_user(target_user_id: str) -> Dict[str, Any]:
    """
    Unmute a user. (Free: 1 req/15 min per user)
    
    Args:
        target_user_id: The ID of the user to unmute
        
    Returns:
        Dictionary with success status or error
    """
    client = get_twitter_client()
    try:
        response = client.unmute(target_user_id=target_user_id)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def get_blocked_users() -> Dict[str, Any]:
    """
    Get users blocked by the authenticated user. (Free: 1 req/15 min per user)
    
    Returns:
        Dictionary with blocked users or error
    """
    client = get_twitter_client()
    try:
        response = client.get_blocked()
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def get_muted_users() -> Dict[str, Any]:
    """
    Get users muted by the authenticated user. (Free: 1 req/24h per user)
    
    Returns:
        Dictionary with muted users or error
    """
    client = get_twitter_client()
    try:
        response = client.get_muted()
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


# =============================================================================
# BOOKMARKS - Available in Free Tier
# =============================================================================

@mcp.tool()
def get_bookmarks(max_results: int = 10) -> Dict[str, Any]:
    """
    Get user's bookmarked tweets. (Free: 1 req/15 min per user)
    
    Args:
        max_results: Max results 1-100 (default 10)
        
    Returns:
        Dictionary with bookmarks or error
    """
    client = get_twitter_client()
    try:
        response = client.get_bookmarks(max_results=max_results)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def bookmark_tweet(tweet_id: str) -> Dict[str, Any]:
    """
    Bookmark a tweet. (Free: 1 req/15 min per user)
    
    Args:
        tweet_id: The ID of the tweet to bookmark
        
    Returns:
        Dictionary with success status or error
    """
    client = get_twitter_client()
    try:
        response = client.bookmark(tweet_id=tweet_id)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def remove_bookmark(tweet_id: str) -> Dict[str, Any]:
    """
    Remove a bookmark. (Free: 1 req/15 min per user)
    
    Args:
        tweet_id: The ID of the tweet to unbookmark
        
    Returns:
        Dictionary with success status or error
    """
    client = get_twitter_client()
    try:
        response = client.remove_bookmark(tweet_id=tweet_id)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


# =============================================================================
# LISTS - Available in Free Tier
# =============================================================================

@mcp.tool()
def get_list(list_id: str) -> Dict[str, Any]:
    """
    Get a list by ID. (Free: 1 req/15 min per user/app)
    
    Args:
        list_id: The list ID
        
    Returns:
        Dictionary with list data or error
    """
    client = get_twitter_client()
    try:
        response = client.get_list(id=list_id)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def get_list_members(list_id: str, max_results: int = 100) -> Dict[str, Any]:
    """
    Get members of a list. (Free: 1 req/15 min per user/app)
    
    Args:
        list_id: The list ID
        max_results: Max results 1-100 (default 100)
        
    Returns:
        Dictionary with list members or error
    """
    client = get_twitter_client()
    try:
        response = client.get_list_members(id=list_id, max_results=max_results)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def get_owned_lists(user_id: str) -> Dict[str, Any]:
    """
    Get lists owned by a user. (Free: 1 req/24h per user/app)
    
    Args:
        user_id: The user's ID
        
    Returns:
        Dictionary with lists or error
    """
    client = get_twitter_client()
    try:
        response = client.get_owned_lists(id=user_id)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def get_list_memberships(user_id: str) -> Dict[str, Any]:
    """
    Get lists a user is a member of. (Free: 1 req/15 min per user/app)
    
    Args:
        user_id: The user's ID
        
    Returns:
        Dictionary with list memberships or error
    """
    client = get_twitter_client()
    try:
        response = client.get_list_memberships(id=user_id)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def get_pinned_lists() -> Dict[str, Any]:
    """
    Get the authenticated user's pinned lists. (Free: 1 req/24h per user/app)
    
    Returns:
        Dictionary with pinned lists or error
    """
    client = get_twitter_client()
    try:
        response = client.get_pinned_lists()
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def create_list(name: str, description: str = None, private: bool = False) -> Dict[str, Any]:
    """
    Create a new list. (Free: 1 req/24h per user)
    
    Args:
        name: List name
        description: Optional description
        private: Whether list is private (default False)
        
    Returns:
        Dictionary with created list or error
    """
    client = get_twitter_client()
    try:
        response = client.create_list(
            name=name,
            description=description,
            private=private
        )
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def delete_list(list_id: str) -> Dict[str, Any]:
    """
    Delete a list. (Free: 1 req/15 min per user)
    
    Args:
        list_id: The list ID
        
    Returns:
        Dictionary with success status or error
    """
    client = get_twitter_client()
    try:
        response = client.delete_list(id=list_id)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def update_list(list_id: str, name: str = None, description: str = None, private: bool = None) -> Dict[str, Any]:
    """
    Update a list. (Free: 1 req/15 min per user)
    
    Args:
        list_id: The list ID
        name: Optional new name
        description: Optional new description
        private: Optional new privacy setting
        
    Returns:
        Dictionary with success status or error
    """
    client = get_twitter_client()
    try:
        response = client.update_list(
            id=list_id,
            name=name,
            description=description,
            private=private
        )
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def add_list_member(list_id: str, user_id: str) -> Dict[str, Any]:
    """
    Add a user to a list. (Free: 1 req/15 min per user)
    
    Args:
        list_id: The list ID
        user_id: The user's ID to add
        
    Returns:
        Dictionary with success status or error
    """
    client = get_twitter_client()
    try:
        response = client.add_list_member(id=list_id, user_id=user_id)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def remove_list_member(list_id: str, user_id: str) -> Dict[str, Any]:
    """
    Remove a user from a list. (Free: 1 req/15 min per user)
    
    Args:
        list_id: The list ID
        user_id: The user's ID to remove
        
    Returns:
        Dictionary with success status or error
    """
    client = get_twitter_client()
    try:
        response = client.remove_list_member(id=list_id, user_id=user_id)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def follow_list(list_id: str) -> Dict[str, Any]:
    """
    Follow a list. (Free: 1 req/15 min per user)
    
    Args:
        list_id: The list ID
        
    Returns:
        Dictionary with success status or error
    """
    client = get_twitter_client()
    try:
        response = client.follow_list(list_id=list_id)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def unfollow_list(list_id: str) -> Dict[str, Any]:
    """
    Unfollow a list. (Free: 1 req/15 min per user)
    
    Args:
        list_id: The list ID
        
    Returns:
        Dictionary with success status or error
    """
    client = get_twitter_client()
    try:
        response = client.unfollow_list(list_id=list_id)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def pin_list(list_id: str) -> Dict[str, Any]:
    """
    Pin a list. (Free: 1 req/15 min per user)
    
    Args:
        list_id: The list ID
        
    Returns:
        Dictionary with success status or error
    """
    client = get_twitter_client()
    try:
        response = client.pin_list(list_id=list_id)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def unpin_list(list_id: str) -> Dict[str, Any]:
    """
    Unpin a list. (Free: 1 req/15 min per user)
    
    Args:
        list_id: The list ID
        
    Returns:
        Dictionary with success status or error
    """
    client = get_twitter_client()
    try:
        response = client.unpin_list(list_id=list_id)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


# =============================================================================
# SPACES - Available in Free Tier (Very Limited)
# =============================================================================

@mcp.tool()
def get_space(space_id: str) -> Dict[str, Any]:
    """
    Get a Space by ID. (Free: 1 req/15 min per user/app)
    
    Args:
        space_id: The Space ID
        
    Returns:
        Dictionary with Space data or error
    """
    client = get_twitter_client()
    try:
        response = client.get_space(id=space_id)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def get_spaces(space_ids: List[str]) -> Dict[str, Any]:
    """
    Get multiple Spaces by IDs. (Free: 1 req/15 min per user/app)
    
    Args:
        space_ids: List of Space IDs (max 100)
        
    Returns:
        Dictionary with Spaces data or error
    """
    client = get_twitter_client()
    try:
        response = client.get_spaces(ids=space_ids)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def search_spaces(query: str) -> Dict[str, Any]:
    """
    Search for Spaces. (Free: 1 req/15 min per user/app)
    
    Args:
        query: Search query
        
    Returns:
        Dictionary with Spaces or error
    """
    client = get_twitter_client()
    try:
        response = client.search_spaces(query=query)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


# =============================================================================
# COMPLIANCE - Available in Free Tier
# =============================================================================

@mcp.tool()
def get_compliance_jobs(job_type: str) -> Dict[str, Any]:
    """
    Get compliance jobs. (Free: 1 req/15 min per app)
    
    Args:
        job_type: Type of job ('tweets' or 'users')
        
    Returns:
        Dictionary with jobs or error
    """
    client = get_twitter_client()
    try:
        response = client.get_compliance_jobs(type=job_type)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def get_compliance_job(job_id: str) -> Dict[str, Any]:
    """
    Get a specific compliance job. (Free: 1 req/15 min per app)
    
    Args:
        job_id: The job ID
        
    Returns:
        Dictionary with job data or error
    """
    client = get_twitter_client()
    try:
        response = client.get_compliance_job(id=job_id)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


@mcp.tool()
def create_compliance_job(job_type: str, name: str = None) -> Dict[str, Any]:
    """
    Create a compliance job. (Free: 1 req/15 min per app)
    
    Args:
        job_type: Type of job ('tweets' or 'users')
        name: Optional job name
        
    Returns:
        Dictionary with created job or error
    """
    client = get_twitter_client()
    try:
        response = client.create_compliance_job(type=job_type, name=name)
        return success_response(response)
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


# =============================================================================
# MEDIA UPLOAD - Available (v1.1 API)
# =============================================================================

@mcp.tool()
def upload_media(file_path: str) -> Dict[str, Any]:
    """
    Upload media to Twitter (API v1.1). Use the returned media_id with create_tweet.
    
    Args:
        file_path: Absolute path to the image/video file
        
    Returns:
        Dictionary with media_id or error
    """
    if not os.path.exists(file_path):
        return {"success": False, "error": f"File not found: {file_path}"}
        
    api = get_twitter_api_v1()
    try:
        media = api.media_upload(filename=file_path)
        return {"success": True, "data": {"media_id": media.media_id_string}}
    except tweepy.TweepyException as e:
        return handle_tweepy_error(e)


# =============================================================================
# USAGE - Available in Free Tier
# =============================================================================

@mcp.tool()
def get_tweet_usage() -> Dict[str, Any]:
    """
    Get your tweet usage stats. (Free: 1 req/15 min per app)
    
    Returns:
        Dictionary with usage data or error
    """
    # Note: This endpoint may require App-only auth
    # Tweepy may not have direct support; this is a placeholder
    return {
        "success": False, 
        "error": "Usage API not directly supported via Tweepy. Use X API dashboard for usage stats."
    }


if __name__ == "__main__":
    mcp.run()
