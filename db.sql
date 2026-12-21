-- ==============================================================================
-- PostgreSQL schema matching database.py (SQLAlchemy models)
-- Run in the database used by DATABASE_URL (default: postgres).
-- ==============================================================================
DROP TABLE IF EXISTS "Report"     CASCADE;
DROP TABLE IF EXISTS "Assignment" CASCADE;
DROP TABLE IF EXISTS "Activity"   CASCADE;
DROP TABLE IF EXISTS "Step"       CASCADE;
DROP TABLE IF EXISTS "Task"       CASCADE;
DROP TABLE IF EXISTS "Employee"   CASCADE;

CREATE TABLE "Employee" (
    "EMP_ID"      SERIAL PRIMARY KEY,
    "EMP_Name"    VARCHAR(100) NOT NULL,
    "EMP_Email"   VARCHAR(150) NOT NULL UNIQUE,
    "Job_Title"   VARCHAR(100),
    "EMP_PWD"     VARCHAR(255) NOT NULL,
    "create_task" BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE "Task" (
    "Task_Id"       SERIAL PRIMARY KEY,
    "task_name"     VARCHAR(150) NOT NULL,
    "CEO_ID"        INT NOT NULL REFERENCES "Employee"("EMP_ID"),
    "Is_Blueprint"  BOOLEAN NOT NULL DEFAULT TRUE,
    "Description"   TEXT
);

CREATE TABLE "Step" (
    "STEP_ID"      SERIAL PRIMARY KEY,
    "Step_Name"    VARCHAR(150) NOT NULL,
    "Dependencies" TEXT,
    "Duration"     INT,
    "Optimistic_Duration" INT NOT NULL DEFAULT 1,
    "Most_Likely_Duration" INT NOT NULL DEFAULT 1,
    "Pessimistic_Duration" INT NOT NULL DEFAULT 1,
    "Task_Id"      INT NOT NULL REFERENCES "Task"("Task_Id") ON DELETE CASCADE
);

CREATE TABLE "Activity" (
    "Activity_Id" SERIAL PRIMARY KEY,
    "Task_Id"     INT NOT NULL REFERENCES "Task"("Task_Id") ON DELETE CASCADE,
    "Step_Id"     INT NOT NULL REFERENCES "Step"("STEP_ID") ON DELETE CASCADE,
    "Start"       TIMESTAMPTZ,
    "Status"      VARCHAR(50) DEFAULT 'Scheduled',
    "End"         TIMESTAMPTZ
);

CREATE TABLE "Assignment" (
    "Activity_Id" INT NOT NULL REFERENCES "Activity"("Activity_Id") ON DELETE CASCADE,
    "Employee_Id" INT NOT NULL REFERENCES "Employee"("EMP_ID")      ON DELETE CASCADE,
    "Role"        VARCHAR(100) NOT NULL,
    PRIMARY KEY ("Activity_Id", "Employee_Id")
);

CREATE TABLE "Report" (
    "Reports_Id"     SERIAL PRIMARY KEY,
    "Creation_Date"  TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    "Report_Content" TEXT NOT NULL,
    "Report_Type"    VARCHAR(50) NOT NULL,
    "EMP_ID"         INT NOT NULL REFERENCES "Employee"("EMP_ID")      ON DELETE CASCADE,
    "Activity_Id"    INT NOT NULL REFERENCES "Activity"("Activity_Id") ON DELETE CASCADE
);

-- Seed demo accounts (passwords stored as MD5, which is what the login checks)
INSERT INTO "Employee" ("EMP_Name","EMP_Email","Job_Title","EMP_PWD","create_task") VALUES
    ('Prof. Rami','proframi@workflow.io',  'Professor',                     md5('admin'), TRUE),
    ('Odai',     'odai@workflow.io','Operations Lead',         md5('123'),  FALSE),
    ('Deiaa',  'deiaa@workflow.io','Logistics Specialist',    md5('123'),  FALSE);
