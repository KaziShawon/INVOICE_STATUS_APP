import logging

class Logger:
    @staticmethod
    def log_error(error_msg):
        logging.error(error_msg)

    @staticmethod
    def log_info(info_msg):
        logging.info(info_msg)