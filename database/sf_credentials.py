# import os
# import sys

# class sf_credentials:

#     def __init__(self):
#         if sys.platform == 'win32' or sys.platform == 'darwin':
#             from dotenv import load_dotenv
#             load_dotenv('../.env')

#         self.__SF_DB = os.getenv("SF_DB")
#         self.__SF_SCHEMA = os.getenv("SF_SCHEMA")
#         self.__SF_ROLE = os.getenv("SF_ROLE")
#         self.__SF_WH = os.getenv("SF_WH")

#     def get_credentials(self):
#         return self.__SF_DB, self.__SF_SCHEMA, self.__SF_ROLE, self.__SF_WH
