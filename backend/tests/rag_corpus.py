"""A short database textbook, written for the RAG tests: one list of pages, each a list of paragraphs."""

PAGES = [
    [
        "Chapter 1 Introduction to Databases",
        "A database is an organized collection of related data that is stored and accessed electronically. "
        "A database management system, or DBMS, is the software that lets users define, create, query and "
        "maintain a database. The DBMS sits between the stored data and the programs that use it.",
        "Before databases, organisations kept data in separate files owned by each program. File-based "
        "systems caused data redundancy, inconsistent copies of the same facts and poor sharing between "
        "departments. A DBMS solves these problems by keeping one shared copy of the data under central control.",
    ],
    [
        "Data models and schemas",
        "A data model describes how data is structured, how records relate to each other and which rules the "
        "data must follow. The relational model, proposed by Edgar Codd in 1970, stores data in tables called "
        "relations. Each table has rows, called tuples, and columns, called attributes.",
        "The schema of a database is its overall design, while an instance is the data stored at a given moment. "
        "Physical data independence means the storage can change without changing the schema seen by programs.",
    ],
    [
        "Chapter 2 Keys and the Entity-Relationship Model",
        "A primary key is an attribute or set of attributes that uniquely identifies each tuple in a relation. "
        "A candidate key is any minimal set of attributes that could serve as the primary key. A foreign key "
        "is an attribute in one table that refers to the primary key of another table, which enforces "
        "referential integrity between the two tables.",
        "The entity-relationship model describes a database as entities, their attributes and the "
        "relationships between them. An ER diagram draws entities as rectangles, attributes as ovals and "
        "relationships as diamonds. Cardinality states whether a relationship is one-to-one, one-to-many or "
        "many-to-many.",
    ],
    [
        "Chapter 3 Normalization",
        "Normalization is the process of organizing the attributes of a relation to reduce data redundancy and "
        "to avoid update, insertion and deletion anomalies. Normalization works by splitting a large table into "
        "smaller tables and linking them with foreign keys.",
        "An update anomaly happens when the same fact is stored in several rows and only some copies are changed. "
        "An insertion anomaly happens when a fact cannot be recorded without unrelated data. A deletion anomaly "
        "happens when removing one fact accidentally removes another.",
        "A functional dependency X -> Y means that the value of X determines the value of Y in every tuple. "
        "Functional dependencies are the basis of every normal form.",
    ],
    [
        "Normal forms",
        "A relation is in first normal form (1NF) when every attribute holds only atomic values and there are no "
        "repeating groups. A relation is in second normal form (2NF) when it is in 1NF and every non-key attribute "
        "is fully functionally dependent on the whole primary key, so there are no partial dependencies.",
        "A relation is in third normal form (3NF) when it is in 2NF and no non-key attribute is transitively "
        "dependent on the primary key. Boyce-Codd normal form (BCNF) is a stronger version of 3NF in which the "
        "left side of every functional dependency must be a superkey.",
        "Decomposition into normal forms should be lossless, so the original table can be rebuilt with a join, "
        "and should preserve dependencies, so every rule can still be checked within one table.",
    ],
    [
        "Chapter 4 Structured Query Language",
        "SQL is the standard language for relational databases. The SELECT statement retrieves rows, the WHERE "
        "clause filters them and the ORDER BY clause sorts the result. INSERT, UPDATE and DELETE change the data.",
        "A join combines rows from two tables using a related column. An inner join returns only the rows that "
        "match in both tables. A left outer join returns every row of the left table, with nulls where the right "
        "table has no match. GROUP BY with aggregate functions such as COUNT, SUM and AVG summarizes groups of rows.",
    ],
    [
        "Chapter 5 Transactions",
        "A transaction is a sequence of database operations that is treated as a single logical unit of work. "
        "Transfer of money between two bank accounts is the classic example: the debit and the credit must both "
        "happen or neither must happen.",
        "Transactions must satisfy the ACID properties. Atomicity means all operations of a transaction complete "
        "or none do. Consistency means a transaction takes the database from one valid state to another. "
        "Isolation means concurrent transactions do not see each other's intermediate results. Durability means "
        "that once a transaction commits, its changes survive crashes and power failures.",
    ],
    [
        "Concurrency control",
        "When transactions run at the same time, problems such as lost updates, dirty reads and unrepeatable reads "
        "can occur. A schedule is serializable when its result equals some serial order of the same transactions.",
        "Two-phase locking guarantees serializability: a transaction acquires all its locks in a growing phase and "
        "releases them in a shrinking phase. Deadlock happens when two transactions each wait for a lock the "
        "other holds, and the DBMS must detect it and abort one of them.",
        "Recovery uses a log of every change. With write-ahead logging, the log record is written to disk before "
        "the data page, so the DBMS can undo uncommitted work and redo committed work after a crash.",
    ],
    [
        "Chapter 6 Indexing",
        "An index is a data structure that speeds up the retrieval of rows by the value of a search key, at the "
        "cost of extra storage and slower writes. Without an index the DBMS must scan every row of the table.",
        "A B+ tree index keeps keys in sorted order in a balanced tree, so search, insertion and range queries "
        "take logarithmic time. A hash index maps a key to a bucket and is fast for equality searches but cannot "
        "answer range queries. A clustered index stores the rows themselves in the order of the index key.",
    ],
]


def units() -> list[dict]:
    """The pages as parsed units, like ExamBuddies extracts from a PDF."""
    return [{"number": i, "title": paras[0], "text": "\n".join(paras)} for i, paras in enumerate(PAGES, start=1)]


def make_pdf(path) -> None:
    import pymupdf

    doc = pymupdf.open()
    for paras in PAGES:
        page = doc.new_page()
        page.insert_textbox(pymupdf.Rect(50, 50, 545, 800), "\n\n".join(paras), fontsize=10)
    doc.save(str(path))
