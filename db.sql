-- DROP SCHEMA public;

CREATE SCHEMA public AUTHORIZATION pg_database_owner;

-- DROP SEQUENCE public."Activity_Activity_Id_seq";

CREATE SEQUENCE public."Activity_Activity_Id_seq"
	INCREMENT BY 1
	MINVALUE 1
	MAXVALUE 2147483647
	START 1
	CACHE 1
	NO CYCLE;
-- DROP SEQUENCE public."Employee_EMP_ID_seq";

CREATE SEQUENCE public."Employee_EMP_ID_seq"
	INCREMENT BY 1
	MINVALUE 1
	MAXVALUE 2147483647
	START 1
	CACHE 1
	NO CYCLE;
-- DROP SEQUENCE public."Notification_Notification_Id_seq";

CREATE SEQUENCE public."Notification_Notification_Id_seq"
	INCREMENT BY 1
	MINVALUE 1
	MAXVALUE 2147483647
	START 1
	CACHE 1
	NO CYCLE;
-- DROP SEQUENCE public."Report_Reports_Id_seq";

CREATE SEQUENCE public."Report_Reports_Id_seq"
	INCREMENT BY 1
	MINVALUE 1
	MAXVALUE 2147483647
	START 1
	CACHE 1
	NO CYCLE;
-- DROP SEQUENCE public."Step_STEP_ID_seq";

CREATE SEQUENCE public."Step_STEP_ID_seq"
	INCREMENT BY 1
	MINVALUE 1
	MAXVALUE 2147483647
	START 1
	CACHE 1
	NO CYCLE;
-- DROP SEQUENCE public."Task_Task_Id_seq";

CREATE SEQUENCE public."Task_Task_Id_seq"
	INCREMENT BY 1
	MINVALUE 1
	MAXVALUE 2147483647
	START 1
	CACHE 1
	NO CYCLE;-- public."Employee" definition

-- Drop table

-- DROP TABLE public."Employee";

CREATE TABLE public."Employee" (
	"EMP_ID" serial4 NOT NULL,
	"EMP_Name" varchar(100) NOT NULL,
	"EMP_Email" varchar(150) NOT NULL,
	"Job_Title" varchar(100) NULL,
	"EMP_PWD" varchar(255) NOT NULL,
	create_task bool DEFAULT false NULL,
	CONSTRAINT "Employee_EMP_Email_key" UNIQUE ("EMP_Email"),
	CONSTRAINT "Employee_pkey" PRIMARY KEY ("EMP_ID")
);


-- public."Task" definition

-- Drop table

-- DROP TABLE public."Task";

CREATE TABLE public."Task" (
	"Task_Id" serial4 NOT NULL,
	"Name" varchar(150) NOT NULL,
	"CEO_ID" int4 NOT NULL,
	"Is_Blueprint" bool DEFAULT true NOT NULL,
	"Description" text NULL,
	CONSTRAINT "Task_pkey" PRIMARY KEY ("Task_Id"),
	CONSTRAINT fk_task_employee FOREIGN KEY ("CEO_ID") REFERENCES public."Employee"("EMP_ID") ON DELETE CASCADE
);


-- public."Notification" definition

-- Drop table

-- DROP TABLE public."Notification";

CREATE TABLE public."Notification" (
	"Notification_Id" serial4 NOT NULL,
	"Employee_Id" int4 NOT NULL,
	"Task_Id" int4 NULL,
	"Notification_Type" varchar(40) NOT NULL,
	"Message" text NOT NULL,
	"Is_Read" bool NOT NULL,
	"Created_At" timestamptz DEFAULT CURRENT_TIMESTAMP NOT NULL,
	CONSTRAINT "Notification_pkey" PRIMARY KEY ("Notification_Id"),
	CONSTRAINT "Notification_Employee_Id_fkey" FOREIGN KEY ("Employee_Id") REFERENCES public."Employee"("EMP_ID") ON DELETE CASCADE,
	CONSTRAINT "Notification_Task_Id_fkey" FOREIGN KEY ("Task_Id") REFERENCES public."Task"("Task_Id") ON DELETE SET NULL
);
CREATE INDEX "ix_Notification_Created_At" ON public."Notification" USING btree ("Created_At");
CREATE INDEX "ix_Notification_Employee_Id" ON public."Notification" USING btree ("Employee_Id");
CREATE INDEX "ix_Notification_Notification_Id" ON public."Notification" USING btree ("Notification_Id");
CREATE INDEX "ix_Notification_Task_Id" ON public."Notification" USING btree ("Task_Id");


-- public."Step" definition

-- Drop table

-- DROP TABLE public."Step";

CREATE TABLE public."Step" (
	"STEP_ID" serial4 NOT NULL,
	"Step_Name" varchar(150) NOT NULL,
	"Dependencies" text NULL,
	"Duration" int4 NULL,
	"Task_Id" int4 NOT NULL,
	CONSTRAINT "Step_pkey" PRIMARY KEY ("STEP_ID"),
	CONSTRAINT fk_step_task FOREIGN KEY ("Task_Id") REFERENCES public."Task"("Task_Id") ON DELETE CASCADE
);


-- public."Step_Dependency" definition

-- Drop table

-- DROP TABLE public."Step_Dependency";

CREATE TABLE public."Step_Dependency" (
	"Step_Id" int4 NOT NULL,
	"Depends_On_Step_Id" int4 NOT NULL,
	CONSTRAINT "Step_Dependency_pkey" PRIMARY KEY ("Step_Id", "Depends_On_Step_Id"),
	CONSTRAINT chk_no_self_dependency CHECK (("Step_Id" <> "Depends_On_Step_Id")),
	CONSTRAINT fk_dep_prereq FOREIGN KEY ("Depends_On_Step_Id") REFERENCES public."Step"("STEP_ID") ON DELETE CASCADE,
	CONSTRAINT fk_dep_step FOREIGN KEY ("Step_Id") REFERENCES public."Step"("STEP_ID") ON DELETE CASCADE
);


-- public."Activity" definition

-- Drop table

-- DROP TABLE public."Activity";

CREATE TABLE public."Activity" (
	"Task_Id" int4 NOT NULL,
	"Step_Id" int4 NOT NULL,
	"Start" timestamptz NULL,
	"Status" varchar(50) NULL,
	"End" timestamptz NULL,
	"Activity_Id" serial4 NOT NULL,
	CONSTRAINT "Activity_pkey" PRIMARY KEY ("Activity_Id"),
	CONSTRAINT fk_activity_step FOREIGN KEY ("Step_Id") REFERENCES public."Step"("STEP_ID") ON DELETE CASCADE,
	CONSTRAINT fk_activity_task FOREIGN KEY ("Task_Id") REFERENCES public."Task"("Task_Id") ON DELETE CASCADE
);


-- public."Assignment" definition

-- Drop table

-- DROP TABLE public."Assignment";

CREATE TABLE public."Assignment" (
	"Employee_Id" int4 NOT NULL,
	"Role" varchar(100) NULL,
	"Activity_Id" int4 NOT NULL,
	CONSTRAINT "Assignment_pkey" PRIMARY KEY ("Activity_Id", "Employee_Id"),
	CONSTRAINT fk_assignment_activity FOREIGN KEY ("Activity_Id") REFERENCES public."Activity"("Activity_Id") ON DELETE CASCADE,
	CONSTRAINT fk_assignment_employee FOREIGN KEY ("Employee_Id") REFERENCES public."Employee"("EMP_ID") ON DELETE CASCADE
);


-- public."Report" definition

-- Drop table

-- DROP TABLE public."Report";

CREATE TABLE public."Report" (
	"Reports_Id" serial4 NOT NULL,
	"Creation_Date" timestamptz DEFAULT CURRENT_TIMESTAMP NULL,
	"Report_Content" text NULL,
	"Report_Type" varchar(50) NULL,
	"EMP_ID" int4 NOT NULL,
	"Activity_Id" int4 NOT NULL,
	CONSTRAINT "Report_pkey" PRIMARY KEY ("Reports_Id"),
	CONSTRAINT fk_report_activity FOREIGN KEY ("Activity_Id") REFERENCES public."Activity"("Activity_Id") ON DELETE CASCADE,
	CONSTRAINT fk_report_employee FOREIGN KEY ("EMP_ID") REFERENCES public."Employee"("EMP_ID") ON DELETE CASCADE
);