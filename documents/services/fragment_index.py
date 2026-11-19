# Holds every fragment's vector in memory so searches don't re-read them from the database.
import threading

import numpy as np
from django.db.models import Count, Max

from documents.models import Fragment


class FragmentIndex:
    """All fragment vectors as one in-memory table, rebuilt when the stored fragments change."""

    __shared = None
    __shared_lock = threading.Lock()

    def __init__(self):
        self.__lock = threading.Lock()
        self.__version = None
        self.__ids, self.__matrix = self.__empty()

    @classmethod
    def get_shared(cls):
        """Return the process-wide index, creating only one even when threads ask at once."""
        if cls.__shared is not None:
            return cls.__shared
        with cls.__shared_lock:
            if cls.__shared is None:
                cls.__shared = cls()
        return cls.__shared

    def invalidate(self):
        """Rebuild the table on the next search."""
        with self.__lock:
            self.__version = None

    def is_empty(self):
        """Return True when there are no stored fragments."""
        ids, _ = self.__current()
        return len(ids) == 0

    def rank(self, prompt_vector, minimum_score):
        """Return the IDs of fragments scoring at least `minimum_score`, best first."""
        ids, matrix = self.__current()
        if len(ids) == 0:
            return []
        scores = matrix @ np.asarray(prompt_vector, dtype=np.float32)
        order = np.argsort(-scores, kind="stable")
        return ids[order[scores[order] >= minimum_score]].tolist()

    def __current(self):
        # One quick query per search. Re-ingesting creates new IDs and deleting lowers the
        # count, so changes made by other processes (like load_ragdocs) are noticed too.
        version = self.__stored_version()
        with self.__lock:
            if version != self.__version:
                self.__ids, self.__matrix = self.__load()
                self.__version = version
            return self.__ids, self.__matrix

    @staticmethod
    def __stored_version():
        totals = Fragment.objects.aggregate(count=Count("id"), newest=Max("id"))
        return totals["count"], totals["newest"]

    @classmethod
    def __load(cls):
        rows = list(Fragment.objects.order_by("id").values_list("id", "vectorization"))
        if not rows:
            return cls.__empty()
        ids = np.array([row[0] for row in rows], dtype=np.int64)
        matrix = np.asarray([row[1] for row in rows], dtype=np.float32)
        return ids, matrix

    @staticmethod
    def __empty():
        return np.zeros(0, dtype=np.int64), np.zeros((0, 0), dtype=np.float32)
