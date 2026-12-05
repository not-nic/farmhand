"""
Module for Farmhand Data validators to be used alongside the pydantic models.
"""


class Validators:
    """
    Farmhand Data validators to be used alongside the pydantic models.
    """

    @staticmethod
    def validate_map_id_or_name_exists(values: dict) -> dict:
        """
        Pydantic Validator to check that either a map_id or map_name exists
        in the FarmRequest object.
        :param values: the values of the incoming object
        :return: Validation Error if neither are provided.
        """
        map_id = values.get("map_id")
        map_name = values.get("map_name")
        if not map_id and not map_name:
            raise ValueError("Either `map_id` or `map_name` must be provided.")
        return values

    @staticmethod
    def validate_months(value) -> str:
        """
        Validator to split months from a list into a string of months separated by a ','
        :param value: the crops months list
        :return: (str) of crop months
        """
        if isinstance(value, list):
            return ", ".join(value)
        return value
