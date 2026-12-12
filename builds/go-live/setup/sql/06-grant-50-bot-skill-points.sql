-- Apply only after the 50 bots have logged out; otherwise GameServer can save
-- stale in-memory TP over this change. Matches both account and character name.
USE [GameDB];
SET NOCOUNT ON;
SET XACT_ABORT ON;

DECLARE @Roster TABLE (AccountName varchar(50) PRIMARY KEY, CharacterName varchar(50) UNIQUE);
INSERT INTO @Roster (AccountName, CharacterName) VALUES
    ('bot01', 'ChampTank01'),
    ('bot02', 'Crusader01'),
    ('bot03', 'Sharpshooter01'),
    ('bot04', 'Cleric01'),
    ('bot05', 'VoyagerSpr01'),
    ('bot06', 'ChampStr01'),
    ('bot07', 'Crusader02'),
    ('bot08', 'Sharpshooter02'),
    ('bot09', 'SealMaster01'),
    ('bot10', 'VoyagerCon01'),
    ('bot11', 'ChampTank02'),
    ('bot12', 'Crusader03'),
    ('bot13', 'Sharpshooter03'),
    ('bot14', 'Cleric02'),
    ('bot15', 'VoyagerSpr02'),
    ('bot16', 'ChampStr02'),
    ('bot17', 'Crusader04'),
    ('bot18', 'Sharpshooter04'),
    ('bot19', 'SealMaster02'),
    ('bot20', 'VoyagerCon02'),
    ('bot21', 'ChampTank03'),
    ('bot22', 'Crusader05'),
    ('bot23', 'Sharpshooter05'),
    ('bot24', 'Cleric03'),
    ('bot25', 'VoyagerSpr03'),
    ('bot26', 'ChampStr03'),
    ('bot27', 'Crusader06'),
    ('bot28', 'Sharpshooter06'),
    ('bot29', 'SealMaster03'),
    ('bot30', 'VoyagerCon03'),
    ('bot31', 'ChampTank04'),
    ('bot32', 'Crusader07'),
    ('bot33', 'Sharpshooter07'),
    ('bot34', 'Cleric04'),
    ('bot35', 'VoyagerSpr04'),
    ('bot36', 'ChampStr04'),
    ('bot37', 'Crusader08'),
    ('bot38', 'Sharpshooter08'),
    ('bot39', 'SealMaster04'),
    ('bot40', 'VoyagerCon04'),
    ('bot41', 'Crusader09'),
    ('bot42', 'Sharpshooter09'),
    ('bot43', 'Cleric05'),
    ('bot44', 'SealMaster05'),
    ('bot45', 'VoyagerSpr05'),
    ('bot46', 'Crusader10'),
    ('bot47', 'Sharpshooter10'),
    ('bot48', 'Cleric06'),
    ('bot49', 'SealMaster06'),
    ('bot50', 'VoyagerCon05');

BEGIN TRY
    BEGIN TRANSACTION;
    DECLARE @Matched int;
    SELECT @Matched = COUNT(*)
    FROM @Roster r
    JOIN dbo.account a ON a.ato_nome = r.AccountName
    JOIN dbo.[character] c ON c.ato_id = a.ato_id
                           AND c.atorNome = r.CharacterName
                           AND c.delflag = 0;
    IF @Matched <> 50
        THROW 51050, 'Expected 50 active bot characters with matching accounts; no points changed.', 1;

    UPDATE c SET tp = 200
    FROM dbo.[character] c
    JOIN dbo.account a ON a.ato_id = c.ato_id
    JOIN @Roster r ON r.AccountName = a.ato_nome AND r.CharacterName = c.atorNome
    WHERE c.delflag = 0;
    IF @@ROWCOUNT <> 50
        THROW 51051, 'Bot skill-point update did not affect exactly 50 rows.', 1;
    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;

SELECT c.atorNome AS CharacterName, a.ato_nome AS AccountName, c.tp AS SkillPoints
FROM @Roster r
JOIN dbo.account a ON a.ato_nome = r.AccountName
JOIN dbo.[character] c ON c.ato_id = a.ato_id AND c.atorNome = r.CharacterName
ORDER BY a.ato_nome;

