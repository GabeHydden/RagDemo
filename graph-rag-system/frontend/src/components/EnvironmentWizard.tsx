import React, { useState } from 'react';
import {
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Stepper,
  Step,
  StepLabel,
  Button,
  TextField,
  Typography,
  Box,
  FormControl,
  FormLabel,
  RadioGroup,
  FormControlLabel,
  Radio,
  Slider,
  CircularProgress,
  Alert,
  Paper,
  Chip,
  Stack,
  IconButton,
  Tooltip,
} from '@mui/material';
import {
  Psychology as PsychologyIcon,
  Edit as EditIcon,
  AutoAwesome as AutoAwesomeIcon,
  ContentCopy as ContentCopyIcon,
  Check as CheckIcon,
} from '@mui/icons-material';
import api from '../config/api';

interface EnvironmentWizardProps {
  open: boolean;
  onClose: () => void;
  onSuccess: (environment: any) => void;
}

const steps = ['Purpose', 'Personality', 'Settings', 'Review & Create'];

const EnvironmentWizard: React.FC<EnvironmentWizardProps> = ({ open, onClose, onSuccess }) => {
  const [activeStep, setActiveStep] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [editingPrompt, setEditingPrompt] = useState(false);
  const [copied, setCopied] = useState(false);
  
  // Wizard state
  const [purpose, setPurpose] = useState('');
  const [name, setName] = useState('');
  const [aiName, setAiName] = useState('');
  const [personality, setPersonality] = useState('professional');
  const [adherenceLevel, setAdherenceLevel] = useState(0.8);
  const [temperature, setTemperature] = useState(0.7);
  const [customInstructions, setCustomInstructions] = useState('');
  
  // Generated settings
  const [generatedSettings, setGeneratedSettings] = useState<any>(null);
  const [editedSystemPrompt, setEditedSystemPrompt] = useState('');
  
  const personalityOptions = [
    { value: 'professional', label: 'Professional', description: 'Clear, concise, and formal' },
    { value: 'friendly', label: 'Friendly', description: 'Warm and conversational' },
    { value: 'academic', label: 'Academic', description: 'Thorough and scholarly' },
    { value: 'creative', label: 'Creative', description: 'Imaginative and innovative' },
    { value: 'technical', label: 'Technical', description: 'Precise and detailed' },
  ];
  
  const handleNext = async () => {
    if (activeStep === 2) {
      // Generate settings
      await generateSettings();
    } else {
      setActiveStep((prev) => prev + 1);
    }
  };
  
  const handleBack = () => {
    setActiveStep((prev) => prev - 1);
  };
  
  const handleReset = () => {
    setActiveStep(0);
    setPurpose('');
    setName('');
    setAiName('');
    setPersonality('professional');
    setAdherenceLevel(0.8);
    setTemperature(0.7);
    setCustomInstructions('');
    setGeneratedSettings(null);
    setError(null);
  };
  
  const generateSettings = async () => {
    setLoading(true);
    setError(null);
    
    try {
      const response = await api.post('/api/v1/environments/wizard', {
        purpose,
        name: name || null,
        personality,
        adherence_level: adherenceLevel,
        temperature,
        custom_instructions: customInstructions || null,
      });
      
      setGeneratedSettings(response.data);
      setEditedSystemPrompt(response.data.system_prompt);
      setActiveStep(3);
    } catch (err: any) {
      console.error('Failed to generate settings:', err);
      const errorMessage = err.response?.data?.detail || err.response?.data?.message || 'Failed to generate settings';
      setError(typeof errorMessage === 'string' ? errorMessage : JSON.stringify(errorMessage));
    } finally {
      setLoading(false);
    }
  };
  
  const createEnvironment = async () => {
    if (!generatedSettings) return;
    
    setLoading(true);
    setError(null);
    
    try {
      // Format settings to match backend expectations
      const formattedSettings = {
        ai_name: aiName || null,
        adherence_level: generatedSettings.settings.adherence_level || adherenceLevel,
        inference_allowed: generatedSettings.settings.adherence_level < 0.8,
        search_depth: generatedSettings.settings.search_depth || 2,
        chunk_limit: generatedSettings.settings.chunk_limit || 10,
        relevance_threshold: generatedSettings.settings.relevance_threshold || 0.7,
        system_prompt: editedSystemPrompt,
        temperature: generatedSettings.settings.temperature || temperature,
        custom_instructions: generatedSettings.settings.custom_instructions || '',
        // Convert personality string to object structure
        personality: {
          tone: generatedSettings.settings.personality || personality,
          formality: personality === 'professional' || personality === 'academic' ? 0.8 : 0.5,
          verbosity: personality === 'academic' || personality === 'creative' ? 0.7 : 0.5,
          use_examples: true,
          use_analogies: personality === 'creative' || personality === 'friendly',
        },
        response_constraints: {
          citation_required: true,
          confidence_threshold: 0.7,
          acknowledge_uncertainty: true,
          avoid_speculation: generatedSettings.settings.adherence_level > 0.7,
        },
        learn_from_conversations: true
      };
      
      const response = await api.post('/api/v1/environments/', {
        name: generatedSettings.name,
        description: generatedSettings.description,
        settings: formattedSettings,
      });
      
      onSuccess(response.data);
      handleReset();
    } catch (err: any) {
      console.error('Failed to create environment:', err);
      const errorMessage = err.response?.data?.detail || err.response?.data?.message || 'Failed to create environment';
      setError(typeof errorMessage === 'string' ? errorMessage : JSON.stringify(errorMessage));
    } finally {
      setLoading(false);
    }
  };
  
  const copySystemPrompt = () => {
    navigator.clipboard.writeText(editedSystemPrompt);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };
  
  const renderStepContent = () => {
    switch (activeStep) {
      case 0: // Purpose
        return (
          <Box sx={{ mt: 2 }}>
            <TextField
              fullWidth
              label="What will this environment be used for?"
              placeholder="e.g., Academic research, creative writing, technical documentation..."
              value={purpose}
              onChange={(e) => setPurpose(e.target.value)}
              multiline
              rows={3}
              sx={{ mb: 3 }}
              required
            />
            
            <TextField
              fullWidth
              label="Environment Name (optional)"
              placeholder="Leave blank to auto-generate"
              value={name}
              onChange={(e) => setName(e.target.value)}
              helperText="A short, memorable name for your environment"
              sx={{ mb: 3 }}
            />
            
            <TextField
              fullWidth
              label="AI Assistant Name (optional)"
              placeholder="e.g., Dungeon Master, Research Assistant, Code Helper"
              value={aiName}
              onChange={(e) => setAiName(e.target.value)}
              helperText="Optional name for the AI that will appear in responses"
            />
          </Box>
        );
        
      case 1: // Personality
        return (
          <Box sx={{ mt: 2 }}>
            <FormControl component="fieldset">
              <FormLabel component="legend" sx={{ mb: 2 }}>
                Choose the personality style
              </FormLabel>
              <RadioGroup
                value={personality}
                onChange={(e) => setPersonality(e.target.value)}
              >
                {personalityOptions.map((option) => (
                  <Paper
                    key={option.value}
                    sx={{
                      p: 2,
                      mb: 1,
                      border: 1,
                      borderColor: personality === option.value ? 'primary.main' : 'divider',
                      cursor: 'pointer',
                      '&:hover': { bgcolor: 'action.hover' },
                    }}
                    onClick={() => setPersonality(option.value)}
                  >
                    <FormControlLabel
                      value={option.value}
                      control={<Radio />}
                      label={
                        <Box>
                          <Typography variant="subtitle1">{option.label}</Typography>
                          <Typography variant="caption" color="text.secondary">
                            {option.description}
                          </Typography>
                        </Box>
                      }
                    />
                  </Paper>
                ))}
              </RadioGroup>
            </FormControl>
          </Box>
        );
        
      case 2: // Settings
        return (
          <Box sx={{ mt: 2 }}>
            <Box sx={{ mb: 4 }}>
              <Typography gutterBottom>
                Adherence to Corpus: {Math.round(adherenceLevel * 100)}%
              </Typography>
              <Slider
                value={adherenceLevel}
                onChange={(_, value) => setAdherenceLevel(value as number)}
                min={0}
                max={1}
                step={0.1}
                marks={[
                  { value: 0, label: 'Creative' },
                  { value: 0.5, label: 'Balanced' },
                  { value: 1, label: 'Strict' },
                ]}
                valueLabelDisplay="auto"
                valueLabelFormat={(value) => `${Math.round(value * 100)}%`}
              />
              <Typography variant="caption" color="text.secondary">
                How closely the assistant should stick to the information in your documents
              </Typography>
            </Box>
            
            <Box sx={{ mb: 4 }}>
              <Typography gutterBottom>
                Response Temperature: {temperature.toFixed(1)}
              </Typography>
              <Slider
                value={temperature}
                onChange={(_, value) => setTemperature(value as number)}
                min={0}
                max={2}
                step={0.1}
                marks={[
                  { value: 0, label: 'Factual' },
                  { value: 1, label: 'Balanced' },
                  { value: 2, label: 'Creative' },
                ]}
                valueLabelDisplay="auto"
              />
              <Typography variant="caption" color="text.secondary">
                Controls the creativity and variability of responses
              </Typography>
            </Box>
            
            <TextField
              fullWidth
              label="Additional Instructions (optional)"
              placeholder="Any specific requirements or behaviors..."
              value={customInstructions}
              onChange={(e) => setCustomInstructions(e.target.value)}
              multiline
              rows={3}
            />
          </Box>
        );
        
      case 3: // Review
        return (
          <Box sx={{ mt: 2 }}>
            {generatedSettings && (
              <>
                <Alert severity="success" sx={{ mb: 2 }}>
                  <Typography variant="subtitle2" gutterBottom>
                    {generatedSettings.explanation}
                  </Typography>
                </Alert>
                
                <Paper sx={{ p: 2, mb: 2 }}>
                  <Typography variant="h6" gutterBottom>
                    {generatedSettings.name}
                  </Typography>
                  <Typography variant="body2" color="text.secondary" gutterBottom>
                    {generatedSettings.description}
                  </Typography>
                  
                  <Stack direction="row" spacing={1} sx={{ mt: 2 }}>
                    <Chip
                      label={`${personality} personality`}
                      size="small"
                      icon={<PsychologyIcon />}
                    />
                    <Chip
                      label={`${Math.round(adherenceLevel * 100)}% adherence`}
                      size="small"
                    />
                    <Chip
                      label={`${temperature.toFixed(1)} temperature`}
                      size="small"
                    />
                  </Stack>
                </Paper>
                
                <Box sx={{ mb: 2 }}>
                  <Box sx={{ display: 'flex', alignItems: 'center', mb: 1 }}>
                    <Typography variant="subtitle1" sx={{ flex: 1 }}>
                      System Prompt
                    </Typography>
                    {!editingPrompt ? (
                      <>
                        <Tooltip title="Copy to clipboard">
                          <IconButton size="small" onClick={copySystemPrompt}>
                            {copied ? <CheckIcon /> : <ContentCopyIcon />}
                          </IconButton>
                        </Tooltip>
                        <Tooltip title="Edit prompt">
                          <IconButton
                            size="small"
                            onClick={() => setEditingPrompt(true)}
                          >
                            <EditIcon />
                          </IconButton>
                        </Tooltip>
                      </>
                    ) : (
                      <Button
                        size="small"
                        onClick={() => setEditingPrompt(false)}
                      >
                        Done Editing
                      </Button>
                    )}
                  </Box>
                  
                  {editingPrompt ? (
                    <TextField
                      fullWidth
                      multiline
                      rows={8}
                      value={editedSystemPrompt}
                      onChange={(e) => setEditedSystemPrompt(e.target.value)}
                      variant="outlined"
                    />
                  ) : (
                    <Paper
                      sx={{
                        p: 2,
                        bgcolor: 'grey.50',
                        maxHeight: 300,
                        overflow: 'auto',
                      }}
                    >
                      <Typography
                        variant="body2"
                        sx={{ whiteSpace: 'pre-wrap', fontFamily: 'monospace' }}
                      >
                        {editedSystemPrompt}
                      </Typography>
                    </Paper>
                  )}
                </Box>
              </>
            )}
          </Box>
        );
        
      default:
        return null;
    }
  };
  
  const canProceed = () => {
    switch (activeStep) {
      case 0:
        return purpose.trim().length > 0;
      case 1:
        return true; // Personality always has a selection
      case 2:
        return true; // Settings have defaults
      case 3:
        return generatedSettings !== null;
      default:
        return false;
    }
  };
  
  return (
    <Dialog open={open} onClose={onClose} maxWidth="md" fullWidth>
      <DialogTitle>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
          <AutoAwesomeIcon color="primary" />
          Create New Environment
        </Box>
      </DialogTitle>
      
      <DialogContent>
        <Stepper activeStep={activeStep} sx={{ mb: 3 }}>
          {steps.map((label) => (
            <Step key={label}>
              <StepLabel>{label}</StepLabel>
            </Step>
          ))}
        </Stepper>
        
        {error && (
          <Alert severity="error" sx={{ mb: 2 }} onClose={() => setError(null)}>
            {error}
          </Alert>
        )}
        
        {loading && activeStep === 3 ? (
          <Box sx={{ display: 'flex', justifyContent: 'center', py: 4 }}>
            <CircularProgress />
          </Box>
        ) : (
          renderStepContent()
        )}
      </DialogContent>
      
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Box sx={{ flex: 1 }} />
        {activeStep > 0 && (
          <Button onClick={handleBack} disabled={loading}>
            Back
          </Button>
        )}
        {activeStep < 3 && (
          <Button
            variant="contained"
            onClick={handleNext}
            disabled={!canProceed() || loading}
          >
            {activeStep === 2 ? 'Generate' : 'Next'}
          </Button>
        )}
        {activeStep === 3 && (
          <Button
            variant="contained"
            onClick={createEnvironment}
            disabled={loading || !generatedSettings}
            startIcon={loading ? <CircularProgress size={20} /> : <AutoAwesomeIcon />}
          >
            Create Environment
          </Button>
        )}
      </DialogActions>
    </Dialog>
  );
};

export default EnvironmentWizard;