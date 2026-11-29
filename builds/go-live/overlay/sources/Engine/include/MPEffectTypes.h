#pragma once

#include "MindPowerAPI.h"
#include "i_effect.h"

#include <cstdio>
#include <cstring>

class MINDPOWER_API CEffPath
{
public:
	CEffPath()
	{
		m_fVel = 1.f;
		m_iCurFrame = 0;
		m_fCurDist = 0;
		m_bEnd = false;
	}

	~CEffPath() {}

	void Copy(CEffPath* pPath)
	{
		m_iFrameCount = pPath->m_iFrameCount;
		memcpy(m_vecPath, pPath->m_vecPath, sizeof(D3DXVECTOR3) * m_iFrameCount);
		memcpy(m_vecDist, pPath->m_vecDist, sizeof(float) * (m_iFrameCount - 1));
		memcpy(m_vecDir, pPath->m_vecDir, sizeof(D3DXVECTOR3) * (m_iFrameCount - 1));
		m_fVel = pPath->m_fVel;
		Reset();
	}

	void Reset() { m_iCurFrame = 0; m_vCurPos = m_vecPath[0]; m_fCurDist = 0; }
	void SetVel(float fvel) { m_fVel = fvel; }
	float GetVel() { return m_fVel; }

	bool LoadPathFromFile(char* pszName);
	bool LoadPathFromFileLet(const char* file);
	void SavePath(FILE* pf);
	void LoadPath(FILE* pf);
	void LoadPathFromMemory(CMemoryBuf* pbuf);

	void FrameMove(float fDailTime)
	{
		if (m_iFrameCount <= 0)
			return;

		m_bEnd = false;
		float fvel = m_fVel * fDailTime;
		m_fCurDist += fvel;
		while (m_fCurDist >= m_vecDist[m_iCurFrame])
		{
			m_fCurDist -= m_vecDist[m_iCurFrame];
			m_iCurFrame++;
			if (m_iCurFrame >= m_iFrameCount - 1)
			{
				m_iCurFrame = 0;
				m_bEnd = true;
			}
		}
		m_vCurPos = m_vecPath[m_iCurFrame] + (m_vecDir[m_iCurFrame] * m_fCurDist);
	}

	D3DXVECTOR3* GetCurPos() { return &m_vCurPos; }
	D3DXVECTOR3* GetNextPos()
	{
		if (m_iCurFrame >= m_iFrameCount - 1)
			return &m_vCurPos;
		return &m_vecPath[m_iCurFrame - 1];
	}
	D3DXVECTOR3* GetCurDir() { return &m_vecDir[m_iCurFrame]; }
	float GetCurDist() { return m_vecDist[m_iCurFrame]; }
	D3DXVECTOR3* GetStart() { return &m_vecPath[0]; }
	D3DXVECTOR3* GetEnd() { return &m_vecPath[m_iFrameCount - 1]; }
	bool IsEnd() { return m_bEnd; }

	bool m_bEnd;
	D3DXVECTOR3 m_vecPath[200];
	float m_vecDist[200];
	D3DXVECTOR3 m_vecDir[200];
	int m_iFrameCount;
	float m_fVel;
	int m_iCurFrame;
	float m_fCurDist;
	D3DXVECTOR3 m_vCurPos;
};

class CEffPathCtrl
{
public:
	CEffPathCtrl() { m_fCurTime = 0; m_fFrameTime = 0.1f; }
	~CEffPathCtrl() {}

	void Update(float dwDailTime, CEffPath* pPath)
	{
		m_fCurTime += dwDailTime;
		if (m_fCurTime >= m_fFrameTime)
		{
			m_iCurFrame++;
			if (m_iCurFrame >= pPath->m_iFrameCount)
				m_iCurFrame = 0;
			m_fCurTime = 0;
		}
		if (m_iCurFrame == pPath->m_iFrameCount - 1)
			m_iNextFrame = m_iCurFrame;
		else
			m_iNextFrame = m_iCurFrame + 1;
		m_fLerp = m_fCurTime / m_fFrameTime;
	}

	int m_iCurFrame;
	int m_iNextFrame;
	float m_fLerp;
	float m_fCurTime;
	float m_fFrameTime;
	D3DXVECTOR3 m_SCurPath;
};

class EffParameter
{
public:
	EffParameter()
	{
		m_bUsePath = false;
		m_szPathName = "";
		m_bUseSound = false;
		m_szSoundName = "";
		m_iIdxTech = 0;
		m_bRotating = false;
		m_fRotaVel = 1;
		m_SVerRota = D3DXVECTOR3(0, 0, 0);
	}
	~EffParameter() {}

	bool m_bUsePath;
	s_string m_szPathName;
	bool m_bUseSound;
	s_string m_szSoundName;
	int m_iIdxTech;
	bool m_bRotating;
	float m_fRotaVel;
	D3DXVECTOR3 m_SVerRota;
};

