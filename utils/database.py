import logging
import os

from dotenv import load_dotenv
from pymongo import DESCENDING, AsyncMongoClient
from pymongo.server_api import ServerApi

# from .droptop import get_community_app, get_community_theme

_logger = logging.getLogger(__name__)

load_dotenv()

# BOT_ENVIRONMENT = os.getenv("ENVIRONMENT", "local") == "local"

# if BOT_ENVIRONMENT:
#     load_dotenv(".env.local")
# else:
#     load_dotenv(".env.prod")


global_data_repo = os.getenv("global_data_repo")
community_apps_repo = os.getenv("community_apps_repo")
community_themes_repo = os.getenv("community_themes_repo")


async def initialize_mongodb(id):
    """
    Initializes the connection to the MongoDB database.

    Args:
        id (str): The id of the database

    Returns:
        bool: If the database was initialized
        client/e: If the database connection was initialized, the client; if not, the error
    """

    try:
        client = AsyncMongoClient(
            id,
            server_api=ServerApi(version="1", strict=True, deprecation_errors=True),
        )
        await client.admin.command("ping")
        _logger.info("Connection to the database successfully initialized")
        return True, client

    except Exception as e:
        _logger.critical(f"Connection to the database failed! -> {e}")
        return False, e


async def db_add_to_changelog(
    db_client, versiontuple, features, modifications, bugfixes
):
    """
    Adds a new entry to the changelog of Droptop

    Args:
        db_client (AsyncMongoClient): The db client
        versiontuple (tuple): The version tuple
        features (list): A list of features
        modifications (list): A list of modifications
        bugfixes (list): A list of bugfixes

    Returns:
        status (int): The status code of the request
    """

    try:
        db = db_client[os.getenv("droptop_cluster")]
        collection = db["Changelog"]

        changelog_entry = {
            "version": f"{versiontuple[0]}.{versiontuple[1]}",
            "features": features,
            "modifications": modifications,
            "bug_fixes": bugfixes,
        }

        await collection.insert_one(changelog_entry)

        return True

    except Exception as e:
        _logger.error(f"Failed to add to the changelog -> {e}")
        return False


async def db_get_downloads(db_client, type, *, uuid=None):
    """
    Gets the number of downloads of Droptop Four

    Args:
        db_client (AsyncMongoClient): The db client
        type (str): The type of the download. Can be 'droptop', 'app' or 'theme'
        uuid (str): The UUID of the app or theme

    Returns:
        status (int): The status code of the request
        data (dict): The data of the request
    """

    try:
        if type == "droptop":
            db = db_client[os.getenv("droptop_cluster")]
            collection = db["Downloads"]
            data = await collection.find_one({"title": "downloads"}, {"_id": False})

        elif type == "app":
            db = db_client[os.getenv("droptop_creations_cluster")]
            collection = db["Community_Apps"]
            data = (await collection.find_one({"uuid": uuid}, {"_id": False}))[
                "downloads"
            ]

        elif type == "theme":
            db = db_client[os.getenv("droptop_creations_cluster")]
            collection = db["Community_Themes"]
            data = (await collection.find_one({"uuid": uuid}, {"_id": False}))[
                "downloads"
            ]

        else:
            return True, None

        return True, data

    except Exception as e:
        _logger.error(f"Failed to get the downloads for {type} -> {e}")
        return False, e


async def db_get_version(db_client):
    """
    Gets the version of Droptop

    Args:
        db_client (AsyncMongoClient): The db client

    Returns:
        status (int): The status code of the request
        data (dict): The data of the request
    """

    try:
        db = db_client[os.getenv("droptop_cluster")]
        collection = db["Version"]

        data = await collection.find_one({"title": "version"}, {"_id": False})

        return True, data["base"]

    except Exception as e:
        _logger.error(f"Failed to get the version -> {e}")
        return False, e


async def db_new_version(db_client, versiontuple, entries):
    """
    Updates the version of Droptop

    Args:
        db_client (AsyncMongoClient): The db client
        versiontuple (tuple): The new version of Droptop
        entries (list): The version entries to update [base, legacy, beta]

    Returns:
        status (int): The status code of the request
    """

    try:
        db = db_client[os.getenv("droptop_cluster")]
        collection = db["Version"]

        await collection.update_one(
            {"title": "version"},
            {
                "$set": {
                    entry: {
                        "version": versiontuple[0],
                        "miniversion": versiontuple[1],
                    }
                    for entry in entries
                }
            },
        )

        return True

    except Exception as e:
        _logger.error(f"Failed to update the version -> {e}")
        return False


async def db_get_creation(
    db_client,
    type,
    *,
    id=None,
    uuid=None,
    name=None,
    name_author=None,
    authorised_members_list=None,
):
    """
    Gets all the Community Apps or Themes of Droptop

    Args:
        db_client (AsyncMongoClient): The db client
        type (str): The type of package [app, theme]
        id (int): The ID of the app
        uuid (str): The UUID of the app
        name (str): The name of the app
        name_author (str): The name & the author of the app
        authorised_members_list (list): A list of authorised members that can edit apps/themes

    Returns:
        status (int): The status code of the request
        data (dict): The data of the request
    """

    try:
        db = db_client[os.getenv("droptop_creations_cluster")]
        if type == "app":
            collection = db["Community_Apps"]
        elif type == "theme":
            collection = db["Community_Themes"]

        query = {}
        if id:
            query["id"] = id
        elif uuid:
            query["uuid"] = uuid
        elif name:
            query["name"] = name
        elif name_author:
            name, author = name_author.split(" - ")
            query["name"] = name
            query["author"] = author

        if authorised_members_list:
            query["authorised_members"] = {"$in": authorised_members_list}
        if id or uuid or name:
            data = await collection.find_one(query, {"_id": False})
        else:
            data = await collection.find(query, {"_id": False}).to_list()

        return True, data

    except Exception as e:
        _logger.error(f"Failed to get the creation -> {e}")
        return False, e


async def db_new_creation(
    db_client,
    type,
    *,
    authorised_members=None,
    title=None,
    author=None,
    description=None,
    changenotes=None,
    rmskin_name=None,
    image_name=None,
    version=None,
    uuid=None,
    author_link=None,
    github_repo=None,
):
    """
    Creates a new app or theme

    Args:
        db_client (AsyncMongoClient): The db client
        type (str): The type of package [app, theme]
        authorised_members (list): A list of authorised members to edit apps/themes
        title (str): The title of the package
        author (str): The author of the package
        description (str): The description of the package
        changenotes (str): The changenotes of the version
        rmskin_name (str): The name of the rmskin package
        image_name (str): The name of the image
        version (str): The version of the package
        uuid (str): The uuid of the package
        author_link (str): The link of the author
        github_repo (str): The link of the repo

    Returns:
        download_link: The download link of the app/theme
        image_link: The image link of the app/theme
        item_id: The id of the app/theme
        uuid (str): The uuid of the package
    """

    new_creation = False

    db = db_client[os.getenv("droptop_creations_cluster")]
    if type == "app":
        collection = db["Community_Apps"]
    elif type == "theme":
        collection = db["Community_Themes"]

    if type == "app":
        success, app = await db_get_creation(db_client, "app", uuid=uuid)
        if success and app and app["version"] != version:
            if not description:
                description = ""
            if not version:
                version = ""
            if not author_link:
                author_link = ""
            if not github_repo:
                github_repo = ""

            if changenotes:
                app["changelog"].append(
                    {"version": version, "changenotes": changenotes}
                )

                app["changelog"].sort(key=lambda x: x["version"], reverse=True)

                changelog = app["changelog"]
            else:
                changelog = app["changelog"]

            await collection.update_one(
                {"uuid": uuid},
                {
                    "$set": {
                        "desc": description,
                        "version": version,
                        "author_link": author_link,
                        "official_link": github_repo,
                        "changelog": changelog,
                    }
                },
            )

            download_link = app["direct_download_link"]
            image_link = app["image_url"]
            item_id = app["id"]

        elif success and not app:
            new_creation = True
        else:
            return None, None, None, None

    else:
        success, theme = await db_get_creation(db_client, "theme", uuid=uuid)
        if success and theme and theme["version"] != version:
            if not description:
                description = ""
            if not version:
                version = ""
            if not author_link:
                author_link = ""
            if not github_repo:
                github_repo = ""

            if changenotes:
                theme["changelog"].append(
                    {"version": version, "changenotes": changenotes}
                )

                theme["changelog"].sort(key=lambda x: x["version"], reverse=True)

                changelog = theme["changelog"]
            else:
                changelog = theme["changelog"]

            await collection.update_one(
                {"uuid": uuid},
                {
                    "$set": {
                        "desc": description,
                        "version": version,
                        "author_link": author_link,
                        "official_link": github_repo,
                        "changelog": changelog,
                    }
                },
            )

            download_link = theme["direct_download_link"]
            image_link = theme["image_url"]
            item_id = theme["id"]
        elif success and not theme:
            new_creation = True
        else:
            return None, None, None, None

    if new_creation:
        last_element = await collection.find_one(sort=[("id", DESCENDING)])
        item_id = last_element["id"] + 1

        if type == "app":
            download_link = f"https://github.com/Droptop-Four/{community_apps_repo}/raw/main/Apps/{rmskin_name.replace(' ', '%20')}"
            image_link = f"https://raw.githubusercontent.com/Droptop-Four/{global_data_repo}/main/data/community_apps/img/{image_name}.webp"
        else:
            download_link = f"https://github.com/Droptop-Four/{community_themes_repo}/raw/main/Themes/{rmskin_name.replace(' ', '%20')}"
            image_link = f"https://raw.githubusercontent.com/Droptop-Four/{global_data_repo}/main/data/community_themes/img/{image_name}.webp"

        if not description:
            description = ""
        if not version:
            version = ""
        if not author_link:
            author_link = ""
        if not github_repo:
            github_repo = ""

        creation = {
            "id": item_id,
            "uuid": uuid,
            "name": title,
            "author": author,
            "author_id": authorised_members[-1],
            "author_link": author_link,
            "desc": description,
            "version": version,
            "downloads": 0,
            "official_link": github_repo,
            "direct_download_link": download_link,
            "secondary_link": "",
            "image_url": image_link,
            "authorised_members": authorised_members,
            "hidden": 0,
            "changelog": [],
        }

        if changenotes:
            creation["changelog"].append(
                {"version": version, "changenotes": changenotes}
            )

            creation["changelog"].sort(key=lambda x: x["version"], reverse=True)
        else:
            creation["changelog"] = []

        await collection.insert_one(creation)

    return download_link, image_link, item_id, uuid


async def db_edit_creation(
    db_client,
    type,
    uuid,
    *,
    author=None,
    description=None,
    author_link=None,
    github_repo=None,
    authorised_members=None,
    version=None,
    changenotes=None,
):
    """
    Edits the specified app or theme

    Args:
        db_client (AsyncMongoClient): The db client
        type (str): The type of package [app, theme]
        uuid (str): The uuid of the app/theme
        author (str): The author of the package
        description (str): The description of the package
        author_link (str): The link of the author
        github_repo (str): The link of the repo
        authorised_members (list): A list of authorised members to edit apps/themes
        version (str): The version of the package
        changenotes (str): The changenotes of the version

    Returns:
        download_link: The download link of the app/theme
        image_link: The image link of the app/theme
        item_id: The id of the app/theme
    """

    db = db_client[os.getenv("droptop_creations_cluster")]
    if type == "app":
        collection = db["Community_Apps"]
    elif type == "theme":
        collection = db["Community_Themes"]

    updated_data = {}

    if version:
        updated_data["version"] = version
    if author:
        updated_data["author"] = author
    if description:
        updated_data["desc"] = description
    if author_link:
        updated_data["author_link"] = author_link
    if github_repo:
        updated_data["official_link"] = github_repo
    if not authorised_members:
        authorised_members = []

    if changenotes:
        changelog = [{"version": version, "changenotes": changenotes}]
    else:
        changelog = []

    result = await collection.update_one(
        {"uuid": uuid},
        {
            "$set": updated_data,
            "$addToSet": {"authorised_members": {"$each": authorised_members}},
            "$push": {"changelog": {"$each": changelog, "$position": 0}},
        },
    )

    success, creation = await db_get_creation(db_client, type, uuid=uuid)

    if success and creation:
        return (
            creation["direct_download_link"],
            creation["image_url"],
            creation["id"],
        )
    else:
        return None, None, None


async def db_delete_creation(db_client, type, uuid):
    """
    Deletes the specified app or theme from its json file

    Args:
        db_client (AsyncMongoClient): The db client
        type (str): The type of package [app, theme]
        uuid (str): The uuid of the app/theme
    """

    db = db_client[os.getenv("droptop_creations_cluster")]
    if type == "app":
        collection = db["Community_Apps"]
    elif type == "theme":
        collection = db["Community_Themes"]

    await collection.delete_one({"uuid": uuid})
