"""
Copyright (c) 2023-2024 Bipinkrish
This file is part of the Zlibrary-API by Bipinkrish
Zlibrary-API / Zlibrary.py

For more information, see:
https://github.com/bipinkrish/Zlibrary-API/
"""

import json
import time
from pathlib import Path

import requests


class ZlibraryDomainError(Exception):
    """Raised when no Z-Library domain is reachable"""


class Zlibrary:
    REQUEST_TIMEOUT = 10
    # Book files are multi-MB; the 10s probe timeout above is for API/domain
    # failover and is far too tight for a file transfer.
    DOWNLOAD_TIMEOUT = 120
    DOMAIN_CACHE_MAX_AGE = 7 * 24 * 3600  # refresh cached domain list weekly
    # Working domains first, each verified against /eapi/user/profile (2026-10-06).
    # Probe the API path, not the web root: a 200 on "/" is no evidence of a
    # usable API host. z-lib.id / z-lib.cx / z-lib.mx / z-lib.tv / z-lib.ac /
    # z-library.uk / zlibrary.ad all serve a Z-Library frontend but no /eapi,
    # while z-lib.gd and article(s).sk answer the API fine despite a 503 on "/".
    # z-library.sk and 1lib.sk no longer resolve at all.
    # https://www.reddit.com/r/zlibrary/wiki/index/access/
    SEED_DOMAINS = ["z-library.ec", "z-lib.gd", "article.sk", "articles.sk"]

    def __init__(
        self,
        email: str = None,
        password: str = None,
        remix_userid: [int, str] = None,
        remix_userkey: str = None,
        domain: str = None,
    ):
        self.__email: str
        self.__name: str
        self.__kindle_email: str
        self.__remix_userid: [int, str]
        self.__remix_userkey: str
        if domain is not None:
            self.__candidates = [domain]
        else:
            self.__candidates = self.__loadCandidates()
        self.__domain_index = 0

        self.__loggedin = False
        self.__headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
            "accept-language": "en-US,en;q=0.9",
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/110.0.0.0 Safari/537.36",
        }
        self.__cookies = {
            "siteLanguageV2": "en",
        }

        if email is not None and password is not None:
            self.login(email, password)
        elif remix_userid is not None and remix_userkey is not None:
            self.loginWithToken(remix_userid, remix_userkey)

    def __setValues(self, response) -> dict[str, str]:
        if not response["success"]:
            return response
        self.__email = response["user"]["email"]
        self.__name = response["user"]["name"]
        self.__kindle_email = response["user"]["kindle_email"]
        self.__remix_userid = str(response["user"]["id"])
        self.__remix_userkey = response["user"]["remix_userkey"]
        self.__cookies["remix_userid"] = self.__remix_userid
        self.__cookies["remix_userkey"] = self.__remix_userkey
        self.__loggedin = True
        self.__refreshDomainCache()
        return response

    def __login(self, email, password) -> dict[str, str]:
        return self.__setValues(
            self.__makePostRequest(
                "/eapi/user/login",
                data={
                    "email": email,
                    "password": password,
                },
                override=True,
            )
        )

    def __checkIDandKey(self, remix_userid, remix_userkey) -> dict[str, str]:
        return self.__setValues(
            self.__makeGetRequest(
                "/eapi/user/profile",
                cookies={
                    "siteLanguageV2": "en",
                    "remix_userid": str(remix_userid),
                    "remix_userkey": remix_userkey,
                },
            )
        )

    def login(self, email: str, password: str) -> dict[str, str]:
        return self.__login(email, password)

    def loginWithToken(
        self, remix_userid: [int, str], remix_userkey: str
    ) -> dict[str, str]:
        return self.__checkIDandKey(remix_userid, remix_userkey)

    @staticmethod
    def __domainsCacheFile() -> Path:
        return Path.home() / ".config" / "my-toolkit" / "zlibrary_domains.json"

    def __loadCandidates(self) -> list:
        candidates = list(self.SEED_DOMAINS)
        try:
            with open(self.__domainsCacheFile()) as f:
                cached = json.load(f).get("domains", [])
        except (OSError, json.JSONDecodeError):
            cached = []
        for domain in cached:
            if domain not in candidates:
                candidates.append(domain)
        return candidates

    def __refreshDomainCache(self) -> None:
        cache_file = self.__domainsCacheFile()
        try:
            if time.time() - cache_file.stat().st_mtime < self.DOMAIN_CACHE_MAX_AGE:
                return
        except OSError:
            pass  # no cache yet
        try:
            response = self.getDomains()
            domains = [
                d["domain"]
                for d in response.get("domains", [])
                if d.get("contentAvailable")
            ]
            if not domains:
                return
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            with open(cache_file, "w") as f:
                json.dump({"domains": domains, "updated": time.time()}, f)
        except Exception:
            pass  # best-effort: failover still works from the seed list

    def __requestWithFailover(self, method: str, path: str, **kwargs) -> dict:
        last_error = None
        while self.__domain_index < len(self.__candidates):
            domain = self.__candidates[self.__domain_index]
            try:
                return requests.request(
                    method,
                    "https://" + domain + path,
                    timeout=self.REQUEST_TIMEOUT,
                    **kwargs,
                ).json()
            except (requests.exceptions.RequestException, ValueError) as e:
                last_error = e
                self.__domain_index += 1
                if self.__domain_index < len(self.__candidates):
                    print(
                        f"{domain} unreachable, "
                        f"trying {self.__candidates[self.__domain_index]}..."
                    )
        raise ZlibraryDomainError(
            "All Z-Library domains failed: "
            + ", ".join(self.__candidates)
            + f" (last error: {last_error}). See "
            "https://www.reddit.com/r/zlibrary/wiki/index/access/ "
            "for current domains."
        )

    def __makePostRequest(
        self, url: str, data: dict = {}, override=False
    ) -> dict[str, str]:
        if not self.isLoggedIn() and override is False:
            print("Not logged in")
            return

        return self.__requestWithFailover(
            "post",
            url,
            data=data,
            cookies=self.__cookies,
            headers=self.__headers,
        )

    def __makeGetRequest(
        self, url: str, params: dict = {}, cookies=None
    ) -> dict[str, str]:
        if not self.isLoggedIn() and cookies is None:
            print("Not logged in")
            return

        return self.__requestWithFailover(
            "get",
            url,
            params=params,
            cookies=self.__cookies if cookies is None else cookies,
            headers=self.__headers,
        )

    def getProfile(self) -> dict[str, str]:
        return self.__makeGetRequest("/eapi/user/profile")

    def getMostPopular(self, switch_language: str = None) -> dict[str, str]:
        if switch_language is not None:
            return self.__makeGetRequest(
                "/eapi/book/most-popular", {"switch-language": switch_language}
            )
        return self.__makeGetRequest("/eapi/book/most-popular")

    def getRecently(self) -> dict[str, str]:
        return self.__makeGetRequest("/eapi/book/recently")

    def getUserRecommended(self) -> dict[str, str]:
        return self.__makeGetRequest("/eapi/user/book/recommended")

    def deleteUserBook(self, bookid: [int, str]) -> dict[str, str]:
        return self.__makeGetRequest(f"/eapi/user/book/{bookid}/delete")

    def unsaveUserBook(self, bookid: [int, str]) -> dict[str, str]:
        return self.__makeGetRequest(f"/eapi/user/book/{bookid}/unsave")

    def getBookForamt(self, bookid: [int, str], hashid: str) -> dict[str, str]:
        return self.__makeGetRequest(f"/eapi/book/{bookid}/{hashid}/formats")

    def getDonations(self) -> dict[str, str]:
        return self.__makeGetRequest("/eapi/user/donations")

    def getUserDownloaded(
        self, order: str = None, page: int = None, limit: int = None
    ) -> dict[str, str]:
        """
        order takes one of the values\n
        ["year",...]
        """
        params = {
            k: v
            for k, v in {"order": order, "page": page, "limit": limit}.items()
            if v is not None
        }
        return self.__makeGetRequest("/eapi/user/book/downloaded", params)

    def getExtensions(self) -> dict[str, str]:
        return self.__makeGetRequest("/eapi/info/extensions")

    def getDomains(self) -> dict[str, str]:
        return self.__makeGetRequest("/eapi/info/domains")

    def getLanguages(self) -> dict[str, str]:
        return self.__makeGetRequest("/eapi/info/languages")

    def getPlans(self, switch_language: str = None) -> dict[str, str]:
        if switch_language is not None:
            return self.__makeGetRequest(
                "/eapi/info/plans", {"switch-language": switch_language}
            )
        return self.__makeGetRequest("/eapi/info/plans")

    def getUserSaved(
        self, order: str = None, page: int = None, limit: int = None
    ) -> dict[str, str]:
        """
        order takes one of the values\n
        ["year",...]
        """
        params = {
            k: v
            for k, v in {"order": order, "page": page, "limit": limit}.items()
            if v is not None
        }
        return self.__makeGetRequest("/eapi/user/book/saved", params)

    def getInfo(self, switch_language: str = None) -> dict[str, str]:
        if switch_language is not None:
            return self.__makeGetRequest(
                "/eapi/info", {"switch-language": switch_language}
            )
        return self.__makeGetRequest("/eapi/info")

    def hideBanner(self) -> dict[str, str]:
        return self.__makeGetRequest("/eapi/user/hide-banner")

    def recoverPassword(self, email: str) -> dict[str, str]:
        return self.__makePostRequest(
            "/eapi/user/password-recovery", {"email": email}, override=True
        )

    def makeRegistration(self, email: str, password: str, name: str) -> dict[str, str]:
        return self.__makePostRequest(
            "/eapi/user/registration",
            {"email": email, "password": password, "name": name},
            override=True,
        )

    def resendConfirmation(self) -> dict[str, str]:
        return self.__makePostRequest("/eapi/user/email/confirmation/resend")

    def saveBook(self, bookid: [int, str]) -> dict[str, str]:
        return self.__makeGetRequest(f"/eapi/user/book/{bookid}/save")

    def sendTo(self, bookid: [int, str], hashid: str, totype: str) -> dict[str, str]:
        return self.__makeGetRequest(f"/eapi/book/{bookid}/{hashid}/send-to-{totype}")

    def getBookInfo(
        self, bookid: [int, str], hashid: str, switch_language: str = None
    ) -> dict[str, str]:
        if switch_language is not None:
            return self.__makeGetRequest(
                f"/eapi/book/{bookid}/{hashid}", {"switch-language": switch_language}
            )
        return self.__makeGetRequest(f"/eapi/book/{bookid}/{hashid}")

    def getSimilar(self, bookid: [int, str], hashid: str) -> dict[str, str]:
        return self.__makeGetRequest(f"/eapi/book/{bookid}/{hashid}/similar")

    def makeTokenSigin(self, name: str, id_token: str) -> dict[str, str]:
        return self.__makePostRequest(
            "/eapi/user/token-sign-in",
            {"name": name, "id_token": id_token},
            override=True,
        )

    def updateInfo(
        self,
        email: str = None,
        password: str = None,
        name: str = None,
        kindle_email: str = None,
    ) -> dict[str, str]:
        return self.__makePostRequest(
            "/eapi/user/update",
            {
                k: v
                for k, v in {
                    "email": email,
                    "password": password,
                    "name": name,
                    "kindle_email": kindle_email,
                }.items()
                if v is not None
            },
        )

    def search(
        self,
        message: str = None,
        yearFrom: int = None,
        yearTo: int = None,
        languages: str = None,
        extensions: [str] = None,
        order: str = None,
        page: int = None,
        limit: int = None,
    ) -> dict[str, str]:
        return self.__makePostRequest(
            "/eapi/book/search",
            {
                k: v
                for k, v in {
                    "message": message,
                    "yearFrom": yearFrom,
                    "yearTo": yearTo,
                    "languages[]": languages,
                    "extensions[]": extensions,
                    "order": order,
                    "page": page,
                    "limit": limit,
                }.items()
                if v is not None
            },
        )

    def __getImageData(self, url: str) -> requests.Response.content:
        res = requests.get(url, headers=self.__headers, timeout=self.REQUEST_TIMEOUT)
        if res.status_code == 200:
            return res.content

    def getImage(self, book: dict[str, str]) -> requests.Response.content:
        return self.__getImageData(book["cover"])

    def __getBookFile(self, bookid: [int, str], hashid: str) -> [(str, bytes), None]:
        response = self.__makeGetRequest(f"/eapi/book/{bookid}/{hashid}/file")

        # 只使用原始文件名，添加扩展名
        filename = response["file"]["description"]
        filename += "." + response["file"]["extension"]

        ddl = response["file"]["downloadLink"]
        headers = self.__headers.copy()
        headers["authority"] = ddl.split("/")[2]

        # This must go through the same proxy as the API calls: the download
        # link is bound to the session/exit IP that requested it, so fetching it
        # directly gets refused. Only the timeout is relaxed -- book files are
        # multi-MB and the 10s probe timeout is far too tight for a transfer.
        res = requests.get(ddl, headers=headers, timeout=self.DOWNLOAD_TIMEOUT)
        if res.status_code != 200:
            raise RuntimeError(
                f"download refused by {headers['authority']} "
                f"(HTTP {res.status_code}) for {filename!r}"
            )
        return filename, res.content

    def downloadBook(self, book: dict[str, str]) -> [(str, bytes), None]:
        return self.__getBookFile(book["id"], book["hash"])

    def isLoggedIn(self) -> bool:
        return self.__loggedin

    def sendCode(self, email: str, password: str, name: str) -> dict[str, str]:
        usr_data = {
            "email": email,
            "password": password,
            "name": name,
            "rx": 215,
            "action": "registration",
            "site_mode": "books",
            "isSinglelogin": 1,
        }
        response = self.__makePostRequest(
            "/papi/user/verification/send-code", data=usr_data, override=True
        )
        if response["success"]:
            response[
                "msg"
            ] = "Verification code is sent to mail, use verify_code to complete registration"
        return response

    def verifyCode(
        self, email: str, password: str, name: str, code: str
    ) -> dict[str, str]:
        usr_data = {
            "email": email,
            "password": password,
            "name": name,
            "verifyCode": code,
            "rx": 215,
            "action": "registration",
            "redirectUrl": "",
            "isModa": True,
            "gg_json_mode": 1,
        }
        return self.__makePostRequest("/rpc.php", data=usr_data, override=True)

    def getDownloadsLeft(self) -> int:
        user_profile: dict = self.getProfile()["user"]
        return user_profile.get("downloads_limit", 10) - user_profile.get(
            "downloads_today", 0
        )
