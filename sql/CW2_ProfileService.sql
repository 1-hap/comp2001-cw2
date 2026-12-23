/* =========================================================================
   COMP2001 CW2 - ProfileService
   Evolved from the CW1 design (schema CW1 in this same database).
   Changes from CW1 are marked "CW2:" in the comments.
   The script drops and recreates the CW2 objects, so it can be re-run.
   It does not touch the CW1 schema.
   ========================================================================= */

IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = 'CW2')
    EXEC('CREATE SCHEMA CW2');
GO

/* ---------- Drop existing CW2 objects (reverse dependency order) ---------- */
DROP VIEW      IF EXISTS CW2.vw_UserProfile;
DROP PROCEDURE IF EXISTS CW2.usp_CreateUser;
DROP PROCEDURE IF EXISTS CW2.usp_GetUserProfile;
DROP PROCEDURE IF EXISTS CW2.usp_GetUserByEmail;
DROP PROCEDURE IF EXISTS CW2.usp_GetSavedTrails;
DROP PROCEDURE IF EXISTS CW2.usp_UpdateUser;
DROP PROCEDURE IF EXISTS CW2.usp_SetUserActivities;
DROP PROCEDURE IF EXISTS CW2.usp_DeleteUser;
DROP TABLE     IF EXISTS CW2.AuditLog;
DROP TABLE     IF EXISTS CW2.SavedTrail;
DROP TABLE     IF EXISTS CW2.UserStatistics;
DROP TABLE     IF EXISTS CW2.UserActivity;
DROP TABLE     IF EXISTS CW2.Users;
DROP TABLE     IF EXISTS CW2.Activity;
DROP TABLE     IF EXISTS CW2.Location;
DROP TABLE     IF EXISTS CW2.Role;
GO

/* ============================== TABLES ============================== */

CREATE TABLE CW2.Role (
    RoleID   INT IDENTITY(1,1) NOT NULL,
    RoleName NVARCHAR(30) NOT NULL,
    CONSTRAINT PK_Role          PRIMARY KEY (RoleID),
    CONSTRAINT UQ_Role_RoleName UNIQUE (RoleName)
);

CREATE TABLE CW2.Location (
    LocationID INT IDENTITY(1,1) NOT NULL,
    City       NVARCHAR(100) NOT NULL,
    Country    NVARCHAR(100) NOT NULL,
    CONSTRAINT PK_Location              PRIMARY KEY (LocationID),
    CONSTRAINT UQ_Location_City_Country UNIQUE (City, Country)
);

CREATE TABLE CW2.Activity (
    ActivityID   INT IDENTITY(1,1) NOT NULL,
    ActivityName NVARCHAR(50) NOT NULL,
    CONSTRAINT PK_Activity              PRIMARY KEY (ActivityID),
    CONSTRAINT UQ_Activity_ActivityName UNIQUE (ActivityName)
);

-- No password column: login is handled by the Authenticator API.
CREATE TABLE CW2.Users (
    UserID      INT IDENTITY(1,1) NOT NULL,
    Username    NVARCHAR(50)  NOT NULL,
    Email       NVARCHAR(254) NOT NULL,
    DateOfBirth DATE          NULL,
    Bio         NVARCHAR(500) NULL,
    PhotoURL    NVARCHAR(500) NULL,
    Units       NVARCHAR(10)  NOT NULL CONSTRAINT DF_Users_Units DEFAULT 'Metric',            -- CW2: preference
    RoleID      INT           NOT NULL,
    LocationID  INT           NULL,
    CreatedAt   DATETIME2(0)  NOT NULL CONSTRAINT DF_Users_CreatedAt DEFAULT SYSUTCDATETIME(), -- CW2
    UpdatedAt   DATETIME2(0)  NULL,                                                           -- CW2
    CONSTRAINT PK_Users          PRIMARY KEY (UserID),
    CONSTRAINT UQ_Users_Username UNIQUE (Username),
    CONSTRAINT UQ_Users_Email    UNIQUE (Email),
    CONSTRAINT FK_Users_Role     FOREIGN KEY (RoleID)     REFERENCES CW2.Role (RoleID),
    CONSTRAINT FK_Users_Location FOREIGN KEY (LocationID) REFERENCES CW2.Location (LocationID),
    CONSTRAINT CK_Users_DateOfBirth    CHECK (DateOfBirth < CONVERT(DATE, GETDATE())),
    CONSTRAINT CK_Users_Email          CHECK (Email LIKE '%_@_%._%'),
    CONSTRAINT CK_Users_UsernameLength CHECK (LEN(Username) >= 3),                    -- CW2
    CONSTRAINT CK_Users_Units          CHECK (Units IN ('Metric', 'Imperial')),       -- CW2
    CONSTRAINT CK_Users_PhotoURL       CHECK (PhotoURL IS NULL OR PhotoURL LIKE 'https://%') -- CW2: secure links only
);

-- Preferred activities with skill level (many-to-many).
CREATE TABLE CW2.UserActivity (
    UserID     INT NOT NULL,
    ActivityID INT NOT NULL,
    SkillLevel NVARCHAR(12) NOT NULL CONSTRAINT DF_UserActivity_SkillLevel DEFAULT 'Beginner',
    CONSTRAINT PK_UserActivity PRIMARY KEY (UserID, ActivityID),
    CONSTRAINT FK_UserActivity_Users FOREIGN KEY (UserID)
        REFERENCES CW2.Users (UserID) ON DELETE CASCADE,
    CONSTRAINT FK_UserActivity_Activity FOREIGN KEY (ActivityID)
        REFERENCES CW2.Activity (ActivityID),
    CONSTRAINT CK_UserActivity_SkillLevel CHECK (SkillLevel IN ('Beginner', 'Intermediate', 'Advanced'))
);

-- CW2: one-to-one summary statistics shown on the profile page.
CREATE TABLE CW2.UserStatistics (
    UserID            INT NOT NULL,
    TotalActivities   INT          NOT NULL CONSTRAINT DF_Stats_Activities DEFAULT 0,
    TotalDistanceKm   DECIMAL(8,2) NOT NULL CONSTRAINT DF_Stats_Distance   DEFAULT 0,
    TotalDurationMins INT          NOT NULL CONSTRAINT DF_Stats_Duration   DEFAULT 0,
    LastUpdated       DATETIME2(0) NULL,
    CONSTRAINT PK_UserStatistics PRIMARY KEY (UserID),
    CONSTRAINT FK_Stats_Users FOREIGN KEY (UserID)
        REFERENCES CW2.Users (UserID) ON DELETE CASCADE,
    CONSTRAINT CK_Stats_Activities CHECK (TotalActivities   >= 0),
    CONSTRAINT CK_Stats_Distance   CHECK (TotalDistanceKm   >= 0),
    CONSTRAINT CK_Stats_Duration   CHECK (TotalDurationMins >= 0)
);

-- CW2: trails a user has saved. TrailID belongs to the TrailService's own
-- database, so there is no foreign key to it (each microservice owns its data).
CREATE TABLE CW2.SavedTrail (
    UserID  INT NOT NULL,
    TrailID INT NOT NULL,
    SavedAt DATETIME2(0) NOT NULL CONSTRAINT DF_SavedTrail_SavedAt DEFAULT SYSUTCDATETIME(),
    CONSTRAINT PK_SavedTrail PRIMARY KEY (UserID, TrailID),
    CONSTRAINT FK_SavedTrail_Users FOREIGN KEY (UserID)
        REFERENCES CW2.Users (UserID) ON DELETE CASCADE,
    CONSTRAINT CK_SavedTrail_TrailID CHECK (TrailID > 0)
);

-- CW2: replaces CW1.UserLog. CW1.UserLog copied the username and email,
-- so personal data stayed behind after a user was deleted. This log keeps
-- only the ID, action and time, and has no foreign key, so it survives deletes.
CREATE TABLE CW2.AuditLog (
    AuditID   INT IDENTITY(1,1) NOT NULL,
    UserID    INT          NOT NULL,
    Action    NVARCHAR(10) NOT NULL,
    ChangedAt DATETIME2(0) NOT NULL CONSTRAINT DF_AuditLog_ChangedAt DEFAULT SYSUTCDATETIME(),
    CONSTRAINT PK_AuditLog PRIMARY KEY (AuditID),
    CONSTRAINT CK_AuditLog_Action CHECK (Action IN ('INSERT', 'UPDATE', 'DELETE'))
);
GO

/* ============================== TRIGGER ============================== */

CREATE TRIGGER CW2.trg_Users_Audit
ON CW2.Users
AFTER INSERT, UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;

    INSERT INTO CW2.AuditLog (UserID, Action)
    SELECT COALESCE(i.UserID, d.UserID),
           CASE WHEN d.UserID IS NULL THEN 'INSERT'
                WHEN i.UserID IS NULL THEN 'DELETE'
                ELSE 'UPDATE' END
    FROM inserted i
    FULL OUTER JOIN deleted d ON i.UserID = d.UserID;
END;
GO

/* ================================ VIEW ================================ */

-- As in CW1, email and date of birth are left out because they are private.
-- CW2: one row per user (CW1 returned one row per activity), plus statistics
-- and the saved trail count.
CREATE VIEW CW2.vw_UserProfile
AS
SELECT u.UserID,
       u.Username,
       u.Bio,
       u.PhotoURL,
       u.Units,
       r.RoleName,
       l.City,
       l.Country,
       u.CreatedAt,
       ISNULL(s.TotalActivities, 0)   AS TotalActivities,
       ISNULL(s.TotalDistanceKm, 0)   AS TotalDistanceKm,
       ISNULL(s.TotalDurationMins, 0) AS TotalDurationMins,
       (SELECT COUNT(*)
          FROM CW2.SavedTrail st
         WHERE st.UserID = u.UserID)  AS SavedTrailCount,
       (SELECT STRING_AGG(a.ActivityName + ' (' + ua.SkillLevel + ')', ', ')
                   WITHIN GROUP (ORDER BY a.ActivityName)
          FROM CW2.UserActivity ua
          JOIN CW2.Activity a ON a.ActivityID = ua.ActivityID
         WHERE ua.UserID = u.UserID)  AS Activities
FROM CW2.Users u
INNER JOIN CW2.Role r          ON r.RoleID = u.RoleID
LEFT JOIN  CW2.Location l      ON l.LocationID = u.LocationID
LEFT JOIN  CW2.UserStatistics s ON s.UserID = u.UserID;
GO

/* ========================= STORED PROCEDURES ========================= */
-- CW2: errors are raised with THROW (CW1 used PRINT, which the API cannot detect).
-- Error numbers: 50001 user not found, 50002 invalid role,
--                50003 city/country incomplete, 50004 unknown activity or bad JSON.

-- CREATE: new profile with only a username (email comes from the login).
CREATE PROCEDURE CW2.usp_CreateUser
    @Username NVARCHAR(50),
    @Email    NVARCHAR(254),
    @RoleName NVARCHAR(30) = 'Member'
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    DECLARE @RoleID INT = (SELECT RoleID FROM CW2.Role WHERE RoleName = @RoleName);
    IF @RoleID IS NULL
    BEGIN
        THROW 50002, 'Invalid role.', 1;
    END;

    BEGIN TRY
        BEGIN TRANSACTION;

            INSERT INTO CW2.Users (Username, Email, RoleID)
            VALUES (@Username, @Email, @RoleID);

            -- SCOPE_IDENTITY (not @@IDENTITY) so the audit trigger's insert is ignored
            DECLARE @NewUserID INT = SCOPE_IDENTITY();

            INSERT INTO CW2.UserStatistics (UserID) VALUES (@NewUserID);

        COMMIT TRANSACTION;

        SELECT @NewUserID AS UserID;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

-- READ: one user's profile (from the view).
CREATE PROCEDURE CW2.usp_GetUserProfile
    @UserID INT
AS
BEGIN
    SET NOCOUNT ON;

    SELECT UserID, Username, Bio, PhotoURL, Units, RoleName, City, Country, CreatedAt,
           TotalActivities, TotalDistanceKm, TotalDurationMins,
           SavedTrailCount, Activities
    FROM CW2.vw_UserProfile
    WHERE UserID = @UserID;
END;
GO

-- READ: look up a user by email after they log in (to get their ID and role).
CREATE PROCEDURE CW2.usp_GetUserByEmail
    @Email NVARCHAR(254)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT u.UserID, u.Username, r.RoleName AS Role
    FROM CW2.Users u
    JOIN CW2.Role r ON r.RoleID = u.RoleID
    WHERE u.Email = @Email;
END;
GO

-- READ: a user's saved trails.
CREATE PROCEDURE CW2.usp_GetSavedTrails
    @UserID INT
AS
BEGIN
    SET NOCOUNT ON;

    SELECT TrailID, SavedAt
    FROM CW2.SavedTrail
    WHERE UserID = @UserID
    ORDER BY SavedAt DESC;
END;
GO

-- UPDATE: CW2: only the fields passed in are changed (NULL = leave as is).
-- CW1 overwrote every column, so a partial update wiped the others.
CREATE PROCEDURE CW2.usp_UpdateUser
    @UserID      INT,
    @Username    NVARCHAR(50)  = NULL,
    @Bio         NVARCHAR(500) = NULL,
    @PhotoURL    NVARCHAR(500) = NULL,
    @DateOfBirth DATE          = NULL,
    @City        NVARCHAR(100) = NULL,
    @Country     NVARCHAR(100) = NULL,
    @Units       NVARCHAR(10)  = NULL,
    @RoleName    NVARCHAR(30)  = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    IF NOT EXISTS (SELECT 1 FROM CW2.Users WHERE UserID = @UserID)
    BEGIN
        THROW 50001, 'User not found.', 1;
    END;

    DECLARE @RoleID INT = NULL;
    IF @RoleName IS NOT NULL
    BEGIN
        SET @RoleID = (SELECT RoleID FROM CW2.Role WHERE RoleName = @RoleName);
        IF @RoleID IS NULL
        BEGIN
            THROW 50002, 'Invalid role.', 1;
        END;
    END;

    IF (@City IS NULL AND @Country IS NOT NULL) OR (@City IS NOT NULL AND @Country IS NULL)
    BEGIN
        THROW 50003, 'City and country must be given together.', 1;
    END;

    BEGIN TRY
        BEGIN TRANSACTION;

            -- Find the location, or add it if it is new
            DECLARE @LocationID INT = NULL;
            IF @City IS NOT NULL
            BEGIN
                SET @LocationID = (SELECT LocationID FROM CW2.Location
                                   WHERE City = @City AND Country = @Country);
                IF @LocationID IS NULL
                BEGIN
                    INSERT INTO CW2.Location (City, Country) VALUES (@City, @Country);
                    SET @LocationID = SCOPE_IDENTITY();
                END;
            END;

            UPDATE CW2.Users
            SET Username    = COALESCE(@Username,    Username),
                Bio         = COALESCE(@Bio,         Bio),
                PhotoURL    = COALESCE(@PhotoURL,    PhotoURL),
                DateOfBirth = COALESCE(@DateOfBirth, DateOfBirth),
                LocationID  = COALESCE(@LocationID,  LocationID),
                Units       = COALESCE(@Units,       Units),
                RoleID      = COALESCE(@RoleID,      RoleID),
                UpdatedAt   = SYSUTCDATETIME()
            WHERE UserID = @UserID;

        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

-- UPDATE: CW2: replace a user's activities and skill levels in one call.
-- @Activities is JSON, e.g. '[{"name":"Hiking","skill_level":"Advanced"}]'
CREATE PROCEDURE CW2.usp_SetUserActivities
    @UserID     INT,
    @Activities NVARCHAR(MAX)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    IF NOT EXISTS (SELECT 1 FROM CW2.Users WHERE UserID = @UserID)
    BEGIN
        THROW 50001, 'User not found.', 1;
    END;

    IF ISJSON(@Activities) = 0
    BEGIN
        THROW 50004, 'Activities must be valid JSON.', 1;
    END;

    -- Reject the whole request if any activity name is unknown
    IF EXISTS (
        SELECT 1
        FROM OPENJSON(@Activities) WITH (name NVARCHAR(50) '$.name') j
        WHERE NOT EXISTS (SELECT 1 FROM CW2.Activity a WHERE a.ActivityName = j.name)
    )
    BEGIN
        THROW 50004, 'Unknown activity.', 1;
    END;

    BEGIN TRY
        BEGIN TRANSACTION;

            DELETE FROM CW2.UserActivity WHERE UserID = @UserID;

            INSERT INTO CW2.UserActivity (UserID, ActivityID, SkillLevel)
            SELECT @UserID, a.ActivityID, ISNULL(j.skill_level, 'Beginner')
            FROM OPENJSON(@Activities)
                 WITH (name NVARCHAR(50) '$.name', skill_level NVARCHAR(12) '$.skill_level') j
            JOIN CW2.Activity a ON a.ActivityName = j.name;

        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

-- DELETE: removes the profile; ON DELETE CASCADE removes all associated data.
CREATE PROCEDURE CW2.usp_DeleteUser
    @UserID INT
AS
BEGIN
    SET NOCOUNT ON;

    IF NOT EXISTS (SELECT 1 FROM CW2.Users WHERE UserID = @UserID)
    BEGIN
        THROW 50001, 'User not found.', 1;
    END;

    DELETE FROM CW2.Users WHERE UserID = @UserID;
END;
GO

/* ============================ SAMPLE DATA ============================ */
-- Same people and details as CW1, plus the new CW2 data.

INSERT INTO CW2.Role (RoleName) VALUES ('Admin'), ('Member');

INSERT INTO CW2.Location (City, Country)
VALUES ('Plymouth', 'United Kingdom'), ('Exeter', 'United Kingdom'), ('London', 'United Kingdom');

INSERT INTO CW2.Activity (ActivityName)
VALUES ('Hiking'), ('Running'), ('Cycling'), ('Walking'), ('Trail Running');

-- The three accounts from the brief (they exist in the Authenticator API).
EXEC CW2.usp_CreateUser @Username = 'Grace Hopper',    @Email = 'grace@plymouth.ac.uk', @RoleName = 'Admin';
EXEC CW2.usp_CreateUser @Username = 'Tim Berners-Lee', @Email = 'tim@plymouth.ac.uk',   @RoleName = 'Member';
EXEC CW2.usp_CreateUser @Username = 'Ada Lovelace',    @Email = 'ada@plymouth.ac.uk',   @RoleName = 'Member';

DECLARE @Grace INT = (SELECT UserID FROM CW2.Users WHERE Email = 'grace@plymouth.ac.uk');
DECLARE @Tim   INT = (SELECT UserID FROM CW2.Users WHERE Email = 'tim@plymouth.ac.uk');
DECLARE @Ada   INT = (SELECT UserID FROM CW2.Users WHERE Email = 'ada@plymouth.ac.uk');

EXEC CW2.usp_UpdateUser @UserID = @Grace, @DateOfBirth = '1990-12-09', @Bio = 'Coastal walks and early starts.',
                        @City = 'Plymouth', @Country = 'United Kingdom';
EXEC CW2.usp_UpdateUser @UserID = @Tim,   @DateOfBirth = '1985-06-08', @Bio = 'Weekend trail runner.',
                        @City = 'London',   @Country = 'United Kingdom', @Units = 'Imperial';
EXEC CW2.usp_UpdateUser @UserID = @Ada,   @DateOfBirth = '1995-12-10', @Bio = 'Exploring Devon by bike.',
                        @City = 'Exeter',   @Country = 'United Kingdom';

EXEC CW2.usp_SetUserActivities @UserID = @Grace,
     @Activities = N'[{"name":"Hiking","skill_level":"Advanced"},{"name":"Running","skill_level":"Beginner"}]';
EXEC CW2.usp_SetUserActivities @UserID = @Tim,
     @Activities = N'[{"name":"Running","skill_level":"Intermediate"}]';
EXEC CW2.usp_SetUserActivities @UserID = @Ada,
     @Activities = N'[{"name":"Hiking","skill_level":"Intermediate"},{"name":"Cycling","skill_level":"Advanced"}]';

UPDATE CW2.UserStatistics SET TotalActivities = 12, TotalDistanceKm = 86.40,  TotalDurationMins = 1290, LastUpdated = SYSUTCDATETIME() WHERE UserID = @Grace;
UPDATE CW2.UserStatistics SET TotalActivities = 5,  TotalDistanceKm = 42.75,  TotalDurationMins = 260,  LastUpdated = SYSUTCDATETIME() WHERE UserID = @Tim;
UPDATE CW2.UserStatistics SET TotalActivities = 27, TotalDistanceKm = 533.10, TotalDurationMins = 1585, LastUpdated = SYSUTCDATETIME() WHERE UserID = @Ada;

INSERT INTO CW2.SavedTrail (UserID, TrailID)
VALUES (@Grace, 1), (@Grace, 4), (@Tim, 2), (@Ada, 1), (@Ada, 3), (@Ada, 5);
GO

/* ===================== CHECK THE VIEW AND AUDIT LOG ===================== */
SELECT * FROM CW2.vw_UserProfile;
SELECT * FROM CW2.AuditLog ORDER BY AuditID;
GO
